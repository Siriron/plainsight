# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
Plainsight: escrow that pays a creator only for a disclosed Bluesky post that stays up.

CONCEPT
-------
A sponsor locks a reward against one Bluesky account (a did:plc identifier) and a short list of required terms
(for example "#ad" and the brand's handle). The creator publishes a top-level post that contains every term and a
memo token bound to the bond and to the creator's wallet, then calls verify_post with the post's record key. Validators
read the post themselves from two Bluesky systems and decide in code, with no model, whether it is the right account's
post, carries the memo and every term, and was indexed before the deadline. The post then has to survive a hold period;
settle_hold reads it again and either pays the creator or refunds the sponsor. Every locked reward has a bounded exit.

Who benefits from a false verdict: the sponsor from "not posted" or "taken down" (keeps the money), the creator from
"posted" or "still up" (gets paid). Neither party chooses the evidence, so a sponsor cannot lie about a deletion and a
creator cannot point the court at a page of their own.

CONSENSUS BOUNDARY
------------------
user action (verify_post / settle_hold) -> evidence (two Bluesky systems, read by every validator) ->
nondeterministic call (web reads) -> equivalence rule (verdict, reason, cid, indexed time and evidence digest agree
exactly; zero tolerance, nothing is a score) -> state update (posted / paid / refunded) -> settlement
(credit a pending balance; claim() moves the money).
    frontend owns   : forms, wallet connection, reading state, the test guide
    contract owns   : bond terms (locked at creation), memo derivation, the verdict rule, the money
    external sources: the post and the account's data-server record

EVIDENCE SOURCES (one line each: host, URL pattern, fetch method, deciding field)
-------------------------------------------------------------------------------
  public.api.bsky.app  /xrpc/app.bsky.feed.getPosts?uris=at://<did>/app.bsky.feed.post/<rkey>    web.get
        deciding fields: author.did, cid, record.text, record has no `reply`, indexedAt (the indexer's own clock)
  plc.directory        /<did>                                                                     web.get
        deciding field: the service entry of type AtprotoPersonalDataServer (must be a Bluesky-run host)
  <that PDS>           /xrpc/com.atproto.repo.getRecord?repo=<did>&collection=app.bsky.feed.post&rkey=<rkey>   web.get
        deciding fields: uri author, cid, value.text, value has no `reply`
The DID comes from the bond, the rkey from the claimant; the claimant cannot supply a URL. Both sources are reduced to
the same facts and judged by the same function. They must agree, or nothing changes.

VERDICTS AND THE BRANCH THAT PRODUCES EACH
------------------------------------------
verify_post:  VALID        both sources show a compliant post indexed on time          (_merge_post, both VALID)
              INVALID      both show a post that breaks a rule (author, reply, memo, term, late)   (_merge_post)
              MISSING      neither source shows the post                               (_merge_post)
              SPLIT        the two sources differ on verdict, reason, cid or text      (_merge_post)
              UNREADABLE   a source could not be read, or shows no time                (_merge_post)
              UNSUPPORTED  the account's data server is not run by Bluesky             (_merge_post)
settle_hold:  HELD         both show the same record, same cid, still compliant        (_merge_hold)
              REMOVED      neither source shows the post                               (_merge_hold)
              ALTERED      both show a record whose cid or content changed             (_merge_hold)
              SPLIT / UNREADABLE as above                                              (_merge_hold)
Only VALID, HELD, REMOVED and ALTERED change a bond. The rest change nothing and anybody may ask again.

DELIBERATE GAPS
---------------
- Bluesky-hosted accounts only (did:plc whose PDS is bsky.social or *.host.bsky.network). The two sources are two Bluesky
  systems, the repository host and the indexer, not two companies. If both reported the same false record the verdict
  would follow them.
- The indexer's time is the clock for the deadline; the creator's own createdAt is never trusted.
- The contract checks that required terms appear. It does not judge what the post says or whether it is advertising.
- No model is used. Every rule is code over JSON.
- This contract was tested in direct mode with mocked web responses. It has not been run against the live network here.
"""

from genlayer import *
from dataclasses import dataclass
import json


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_APPVIEW = "https://public.api.bsky.app"
_PLC = "https://plc.directory"
_POST_COLLECTION = "app.bsky.feed.post"

_MIN_DEADLINE_AHEAD = 600          # a deadline is at least 10 minutes away when the bond is made
_MAX_DEADLINE_AHEAD = 90 * 86400
_MIN_HOLD = 300                    # the post must stay up at least 5 minutes after it is indexed
_MAX_HOLD = 30 * 86400
_VERIFY_GRACE = 1800               # verify_post stays open this long after the deadline; the post time must still be on time
_SETTLE_WINDOW = 86400             # after the hold ends, settle_hold has this long before force_close opens

_MAX_TERMS = 5
_MAX_TERM_LEN = 40
_MAX_TEXT_LEN = 2000

_RKEY_CHARS = "234567abcdefghijklmnopqrstuvwxyz"
_DID_CHARS = "abcdefghijklmnopqrstuvwxyz234567"

_VALID, _INVALID, _MISSING = "VALID", "INVALID", "MISSING"
_SPLIT, _UNREADABLE, _UNSUPPORTED = "SPLIT", "UNREADABLE", "UNSUPPORTED"
_HELD, _REMOVED, _ALTERED = "HELD", "REMOVED", "ALTERED"
_POST_VERDICTS = (_VALID, _INVALID, _MISSING, _SPLIT, _UNREADABLE, _UNSUPPORTED)
_HOLD_VERDICTS = (_HELD, _REMOVED, _ALTERED, _SPLIT, _UNREADABLE)
_AGREE_KEYS = ("verdict", "why", "cid", "ts", "evidence")

_JOIN_DELIM = "\u241e"


# ---------------------------------------------------------------------------
# Plain helpers (deterministic, no storage, no nondet)
# ---------------------------------------------------------------------------

def _join_list(items) -> str:
    return _JOIN_DELIM.join([str(i).replace(_JOIN_DELIM, "") for i in items])


def _split_list(joined) -> list:
    if not joined:
        return []
    return joined.split(_JOIN_DELIM)


def _sanitize(text, max_len=_MAX_TEXT_LEN) -> str:
    if text is None or not isinstance(text, str):
        return ""
    cleaned = "".join(ch for ch in text if ch.isprintable() or ch in ("\n", " "))
    cleaned = cleaned.replace("```", "'''").replace("---", "- - -")
    cleaned = cleaned.replace("<|", "[ ").replace("|>", " ]")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len]
    return cleaned.strip()


_K = (
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
)


def _rotr(x, n) -> int:
    return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF


def _sha256_hex(text) -> str:
    """SHA-256 of a UTF-8 string in integer arithmetic only, so the contract does not depend on a hashing module."""
    data = text.encode("utf-8")
    h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
    padded = data + b"\x80" + b"\x00" * ((55 - len(data)) % 64) + (len(data) * 8).to_bytes(8, "big")
    for off in range(0, len(padded), 64):
        w = [int.from_bytes(padded[off + 4 * i: off + 4 * i + 4], "big") for i in range(16)]
        for i in range(16, 64):
            s0 = _rotr(w[i - 15], 7) ^ _rotr(w[i - 15], 18) ^ (w[i - 15] >> 3)
            s1 = _rotr(w[i - 2], 17) ^ _rotr(w[i - 2], 19) ^ (w[i - 2] >> 10)
            w.append((w[i - 16] + s0 + w[i - 7] + s1) & 0xFFFFFFFF)
        a, b, c, d, e, f, g, hh = h
        for i in range(64):
            s1 = _rotr(e, 6) ^ _rotr(e, 11) ^ _rotr(e, 25)
            ch = (e & f) ^ ((~e & 0xFFFFFFFF) & g)
            t1 = (hh + s1 + ch + _K[i] + w[i]) & 0xFFFFFFFF
            s0 = _rotr(a, 2) ^ _rotr(a, 13) ^ _rotr(a, 22)
            mj = (a & b) ^ (a & c) ^ (b & c)
            t2 = (s0 + mj) & 0xFFFFFFFF
            hh, g, f, e, d, c, b, a = g, f, e, (d + t1) & 0xFFFFFFFF, c, b, a, (t1 + t2) & 0xFFFFFFFF
        h = [(x + y) & 0xFFFFFFFF for x, y in zip(h, [a, b, c, d, e, f, g, hh])]
    return "".join(format(x, "08x") for x in h)


def _pct(text) -> str:
    out = []
    for byte in text.encode("utf-8"):
        ch = chr(byte)
        if ch.isalnum() and byte < 128 or ch in "-._~":
            out.append(ch)
        else:
            out.append("%" + format(byte, "02X"))
    return "".join(out)


def _valid_did(did) -> bool:
    if not isinstance(did, str) or not did.startswith("did:plc:"):
        return False
    body = did[8:]
    return len(body) == 24 and all(ch in _DID_CHARS for ch in body)


def _valid_rkey(rkey) -> bool:
    return isinstance(rkey, str) and len(rkey) == 13 and all(ch in _RKEY_CHARS for ch in rkey)


def memo_token(bond_id, wallet) -> str:
    """The token a post must carry: bound to this bond and to the wallet that will be paid."""
    return "ps-" + _sha256_hex("plainsight|" + str(int(bond_id)) + "|" + str(wallet).strip().lower())[:16]


def _is_word_char(ch) -> bool:
    return ch.isalnum() or ch == "_"


def _has_token(text_lower, token_lower) -> bool:
    """token_lower appears in text_lower as a whole token, not inside a longer word."""
    if not token_lower:
        return False
    start = 0
    while True:
        i = text_lower.find(token_lower, start)
        if i < 0:
            return False
        before = text_lower[i - 1] if i > 0 else " "
        after_i = i + len(token_lower)
        after = text_lower[after_i] if after_i < len(text_lower) else " "
        edge_before = _is_word_char(token_lower[0]) and _is_word_char(before)
        edge_after = _is_word_char(token_lower[-1]) and _is_word_char(after)
        if not edge_before and not edge_after:
            return True
        start = i + 1


def _iso_to_epoch(raw) -> int:
    """ISO-8601 UTC with a trailing Z, to Unix seconds, integer arithmetic only. 0 when absent or malformed."""
    try:
        if not isinstance(raw, str) or len(raw) < 19:
            return 0
        s = raw.strip()
        if not s.endswith("Z"):
            return 0
        s = s[:-1].split(".")[0]
        date_part, _, time_part = s.partition("T")
        y_str, m_str, d_str = date_part.split("-")
        hh_str, mm_str, ss_str = time_part.split(":")
        if not (y_str.isdigit() and m_str.isdigit() and d_str.isdigit()
                and hh_str.isdigit() and mm_str.isdigit() and ss_str.isdigit()):
            return 0
        year, month, day = int(y_str), int(m_str), int(d_str)
        hour, minute, second = int(hh_str), int(mm_str), int(ss_str)
        if not (1970 <= year <= 9999 and 1 <= month <= 12 and 1 <= day <= 31):
            return 0
        if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 60):
            return 0
        dim = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        days = 0
        for y in range(1970, year):
            days += 366 if ((y % 4 == 0 and y % 100 != 0) or y % 400 == 0) else 365
        for m in range(1, month):
            days += 29 if (m == 2 and ((year % 4 == 0 and year % 100 != 0) or year % 400 == 0)) else dim[m - 1]
        days += day - 1
        return days * 86400 + hour * 3600 + minute * 60 + second
    except Exception:
        return 0


def _now_epoch_seconds() -> int:
    try:
        raw = gl.message_raw.get("datetime", None) if isinstance(gl.message_raw, dict) else None
        return _iso_to_epoch(raw)
    except Exception:
        return 0


def _pds_host(endpoint) -> str:
    """The host of a Bluesky-run data server, or "" for anything else."""
    if not isinstance(endpoint, str) or not endpoint.startswith("https://"):
        return ""
    host = endpoint[8:].rstrip("/")
    if host == "" or not all(ch in "abcdefghijklmnopqrstuvwxyz0123456789.-" for ch in host):
        return ""
    if host == "bsky.social" or host.endswith(".host.bsky.network"):
        return host
    return ""


def _parse_terms(raw) -> list:
    if not isinstance(raw, str):
        return []
    terms, seen = [], set()
    for part in raw.split("\n"):
        t = part.strip()
        if t == "":
            continue
        clean = _sanitize(t, _MAX_TERM_LEN)
        assert clean == t and _JOIN_DELIM not in t, "term has unsupported characters or is too long"
        if t.lower() not in seen:
            seen.add(t.lower())
            terms.append(t)
    return terms


# ---------------------------------------------------------------------------
# Evidence: read, reduce, judge, merge. All of this runs inside the nondet block, only on plain values.
# ---------------------------------------------------------------------------

def _get(url):
    """(status, json or None)."""
    try:
        res = gl.nondet.web.get(url)
    except Exception:
        return 0, None
    status = int(getattr(res, "status", 0) or 0)
    body = getattr(res, "body", b"")
    try:
        text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
        return status, json.loads(text)
    except Exception:
        return status, None


def _read_appview(did, rkey):
    uri = "at://" + did + "/" + _POST_COLLECTION + "/" + rkey
    status, doc = _get(_APPVIEW + "/xrpc/app.bsky.feed.getPosts?uris=" + _pct(uri))
    if status != 200 or not isinstance(doc, dict) or not isinstance(doc.get("posts"), list):
        return None
    for p in doc["posts"]:
        if isinstance(p, dict) and p.get("uri") == uri:
            rec = p.get("record")
            if not isinstance(rec, dict):
                rec = {}
            author = p.get("author")
            if not isinstance(author, dict):
                author = {}
            return {"found": True, "author": str(author.get("did", "")), "cid": str(p.get("cid", "")),
                    "text": rec.get("text") if isinstance(rec.get("text"), str) else "",
                    "reply": "reply" in rec, "indexed": str(p.get("indexedAt", ""))}
    return {"found": False}


def _read_pds(did, rkey):
    status, doc = _get(_PLC + "/" + did)
    if status == 404 or status == 410:
        return {"found": False}
    if status != 200 or not isinstance(doc, dict):
        return None
    endpoint = ""
    services = doc.get("service")
    if isinstance(services, list):
        for s in services:
            if isinstance(s, dict) and s.get("type") == "AtprotoPersonalDataServer":
                endpoint = str(s.get("serviceEndpoint", ""))
    host = _pds_host(endpoint)
    if host == "":
        return {"unsupported": True}
    url = "https://" + host + "/xrpc/com.atproto.repo.getRecord?repo=" + did + "&collection=" + _POST_COLLECTION + "&rkey=" + rkey
    status, doc = _get(url)
    if status == 400 and isinstance(doc, dict) and doc.get("error") == "RecordNotFound":
        return {"found": False}
    if status != 200 or not isinstance(doc, dict):
        return None
    value = doc.get("value")
    if not isinstance(value, dict):
        value = {}
    uri = str(doc.get("uri", ""))
    author = uri[5:].split("/")[0] if uri.startswith("at://") else ""
    return {"found": True, "author": author, "cid": str(doc.get("cid", "")),
            "text": value.get("text") if isinstance(value.get("text"), str) else "",
            "reply": "reply" in value, "indexed": ""}


def _judge_source(f, did, memo, terms) -> dict:
    """One source's facts against the bond. The same rule for every source."""
    if f is None:
        return {"verdict": _UNREADABLE, "why": "", "cid": "", "tsha": ""}
    if f.get("unsupported"):
        return {"verdict": _UNSUPPORTED, "why": "", "cid": "", "tsha": ""}
    if not f.get("found"):
        return {"verdict": _MISSING, "why": "the source shows no such post", "cid": "", "tsha": ""}
    cid = str(f.get("cid", ""))
    text = str(f.get("text", ""))
    tsha = _sha256_hex(text)
    low = text.lower()
    if f.get("author") != did:
        return {"verdict": _INVALID, "why": "the post belongs to another account", "cid": cid, "tsha": tsha}
    if f.get("reply"):
        return {"verdict": _INVALID, "why": "the post is a reply, not a top-level post", "cid": cid, "tsha": tsha}
    if not _has_token(low, memo.lower()):
        return {"verdict": _INVALID, "why": "the post does not carry the memo for this bond and wallet", "cid": cid, "tsha": tsha}
    for t in terms:
        if not _has_token(low, t.lower()):
            return {"verdict": _INVALID, "why": "the post is missing the required term: " + t, "cid": cid, "tsha": tsha}
    return {"verdict": _VALID, "why": "the post carries the memo and every required term", "cid": cid, "tsha": tsha}


def _out(verdict, why="", cid="", ts=0, evidence="") -> dict:
    return {"verdict": verdict, "why": why, "cid": cid, "ts": int(ts), "evidence": evidence}


def _digest(did, rkey, verdict, cid, ts, memo, tsha) -> str:
    return _sha256_hex("|".join(["bsky", did, rkey, verdict, cid, str(int(ts)), memo, tsha]))


def _merge_post(a, b, a_raw, did, rkey, memo, deadline) -> dict:
    if _UNSUPPORTED in (a["verdict"], b["verdict"]):
        return _out(_UNSUPPORTED, "the account's data server is not run by Bluesky; Plainsight supports Bluesky-hosted accounts only")
    if _UNREADABLE in (a["verdict"], b["verdict"]):
        return _out(_UNREADABLE, "a source could not be read; nothing changed")
    if a["verdict"] != b["verdict"]:
        return _out(_SPLIT, "the two sources disagree: " + a["verdict"] + " and " + b["verdict"])
    if a["verdict"] == _MISSING:
        return _out(_MISSING, "neither source shows the post")
    if a["cid"] != b["cid"] or a["tsha"] != b["tsha"] or a["why"] != b["why"]:
        return _out(_SPLIT, "the two sources show different records")
    if a["verdict"] == _INVALID:
        return _out(_INVALID, a["why"], a["cid"], 0, _digest(did, rkey, _INVALID, a["cid"], 0, memo, a["tsha"]))
    ts = _iso_to_epoch(a_raw.get("indexed") if isinstance(a_raw, dict) else "")
    if ts == 0:
        return _out(_UNREADABLE, "the indexer shows no time for the post")
    if ts > deadline:
        return _out(_INVALID, "the post was indexed after the deadline", a["cid"], ts, _digest(did, rkey, _INVALID, a["cid"], ts, memo, a["tsha"]))
    return _out(_VALID, a["why"], a["cid"], ts, _digest(did, rkey, _VALID, a["cid"], ts, memo, a["tsha"]))


def check_post(did, rkey, memo, terms, deadline) -> dict:
    try:
        a_raw = _read_appview(did, rkey)
        b_raw = _read_pds(did, rkey)
    except Exception:
        return _out(_UNREADABLE, "a source could not be read; nothing changed")
    a = _judge_source(a_raw, did, memo, terms)
    b = _judge_source(b_raw, did, memo, terms)
    return _merge_post(a, b, a_raw, did, rkey, memo, deadline)


def _hold_class(j, expected_cid) -> str:
    if j["verdict"] in (_UNREADABLE, _UNSUPPORTED):
        return _UNREADABLE
    if j["verdict"] == _MISSING:
        return _REMOVED
    if j["verdict"] == _VALID and j["cid"] == expected_cid:
        return _HELD
    return _ALTERED


def check_hold(did, rkey, memo, terms, expected_cid) -> dict:
    try:
        a_raw = _read_appview(did, rkey)
        b_raw = _read_pds(did, rkey)
    except Exception:
        return _out(_UNREADABLE, "a source could not be read; nothing changed")
    ca = _hold_class(_judge_source(a_raw, did, memo, terms), expected_cid)
    cb = _hold_class(_judge_source(b_raw, did, memo, terms), expected_cid)
    if _UNREADABLE in (ca, cb):
        return _out(_UNREADABLE, "a source could not be read; nothing changed")
    if ca != cb:
        return _out(_SPLIT, "the two sources disagree: " + ca + " and " + cb)
    why = {_HELD: "both sources still show the verified post, unchanged",
           _REMOVED: "neither source shows the post any more",
           _ALTERED: "the record changed after it was verified"}[ca]
    return _out(ca, why, expected_cid, 0, _digest(did, rkey, ca, expected_cid, 0, memo, ""))


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

@allow_storage
@dataclass
class Bond:
    bond_id: u256
    sponsor: Address
    creator_did: str
    terms: str
    reward: u256
    deadline: u256
    hold_seconds: u256
    status: str
    creator_wallet: str
    post_rkey: str
    post_cid: str
    posted_at: u256
    last_check: str
    note: str


class Plainsight(gl.Contract):
    bonds: TreeMap[u256, Bond]
    next_id: u256
    pending: TreeMap[str, u256]
    by_sponsor: TreeMap[str, str]
    by_did: TreeMap[str, str]
    used_posts: TreeMap[str, u256]

    def __init__(self):
        self.next_id = u256(1)

    # ------------------------------------------------------------------ helpers on storage

    def _index_add(self, which, key, bond_id):
        index = self.by_sponsor if which == "sponsor" else self.by_did
        current = _split_list(index.get(key, ""))
        current.append(str(int(bond_id)))
        index[key] = _join_list(current)

    def _credit(self, address_key, amount):
        key = address_key.strip().lower()
        self.pending[key] = u256(int(self.pending.get(key, u256(0))) + int(amount))

    # ------------------------------------------------------------------ writes: no nondet

    @gl.public.write.payable
    def create_bond(self, creator_did: str, terms: str, deadline: u256, hold_seconds: u256) -> str:
        reward = int(gl.message.value)
        assert reward > 0, "attach a reward"
        did = _sanitize(creator_did, 64)
        assert _valid_did(did), "creator_did must be a did:plc identifier"
        term_list = _parse_terms(terms)
        assert 1 <= len(term_list) <= _MAX_TERMS, "give between 1 and 5 required terms"
        now = _now_epoch_seconds()
        assert now > 0, "clock unavailable"
        dl, hold = int(deadline), int(hold_seconds)
        assert now + _MIN_DEADLINE_AHEAD <= dl <= now + _MAX_DEADLINE_AHEAD, "deadline out of range"
        assert _MIN_HOLD <= hold <= _MAX_HOLD, "hold period out of range"

        bid = self.next_id
        self.next_id = u256(int(self.next_id) + 1)
        sponsor_key = gl.message.sender_address.as_hex.lower()
        self.bonds[bid] = Bond(
            bond_id=bid, sponsor=gl.message.sender_address, creator_did=did, terms=_join_list(term_list),
            reward=u256(reward), deadline=u256(dl), hold_seconds=u256(hold), status="open",
            creator_wallet="", post_rkey="", post_cid="", posted_at=u256(0), last_check="", note="",
        )
        self._index_add("sponsor", sponsor_key, bid)
        self._index_add("did", did, bid)
        return json.dumps({"bond_id": int(bid), "status": "open"})

    @gl.public.write
    def reclaim(self, bond_id: u256) -> str:
        assert bond_id in self.bonds, "not found"
        b = self.bonds[bond_id]
        assert b.status == "open", "wrong state"
        assert gl.message.sender_address.as_hex.lower() == b.sponsor.as_hex.lower(), "only the sponsor can reclaim"
        assert _now_epoch_seconds() > int(b.deadline) + _VERIFY_GRACE, "the verification window is still open"
        reward = int(b.reward)
        b.status = "expired"
        b.note = "no compliant post was verified before the window closed"
        self.bonds[bond_id] = b
        self._credit(b.sponsor.as_hex, reward)
        return json.dumps({"bond_id": int(bond_id), "status": "expired", "credited": reward})

    @gl.public.write
    def force_close(self, bond_id: u256) -> str:
        assert bond_id in self.bonds, "not found"
        b = self.bonds[bond_id]
        assert b.status == "posted", "wrong state"
        assert _now_epoch_seconds() >= int(b.posted_at) + int(b.hold_seconds) + _SETTLE_WINDOW, "the settle window is still open"
        reward = int(b.reward)
        half = reward // 2
        creator, sponsor = b.creator_wallet, b.sponsor.as_hex
        b.status = "closed_split"
        b.note = "the hold could not be settled in time; the reward was split evenly"
        self.bonds[bond_id] = b
        self._credit(creator, half)
        self._credit(sponsor, reward - half)
        return json.dumps({"bond_id": int(bond_id), "status": "closed_split", "creator": half, "sponsor": reward - half})

    @gl.public.write
    def claim(self) -> str:
        key = gl.message.sender_address.as_hex.lower()
        amount = self.pending.get(key, u256(0))
        assert int(amount) > 0, "nothing to claim"
        self.pending[key] = u256(0)
        gl.get_contract_at(gl.message.sender_address).emit_transfer(value=amount)
        return json.dumps({"claimed": int(amount)})

    # ------------------------------------------------------------------ writes: nondet

    @gl.public.write
    def verify_post(self, bond_id: u256, rkey: str) -> str:
        assert bond_id in self.bonds, "not found"
        b = self.bonds[bond_id]
        assert b.status == "open", "wrong state"
        assert _now_epoch_seconds() <= int(b.deadline) + _VERIFY_GRACE, "verification window closed"
        wallet = gl.message.sender_address.as_hex.lower()
        assert wallet != b.sponsor.as_hex.lower(), "the sponsor cannot claim its own bond"
        post_id = _sanitize(rkey, 32)
        assert _valid_rkey(post_id), "invalid rkey"
        post_key = b.creator_did + "/" + post_id
        assert post_key not in self.used_posts, "post already used"

        b_mem = gl.storage.copy_to_memory(b)
        did = b_mem.creator_did
        terms = _split_list(b_mem.terms)
        deadline = int(b_mem.deadline)
        memo = memo_token(bond_id, wallet)

        def leader_fn():
            return check_post(did, post_id, memo, terms, deadline)

        def validator_fn(leaders_res) -> bool:
            if not isinstance(leaders_res, gl.vm.Return):
                return False
            theirs = leaders_res.calldata
            if not isinstance(theirs, dict) or theirs.get("verdict") not in _POST_VERDICTS:
                return False
            try:
                mine = leader_fn()
            except Exception:
                return False
            return all(mine.get(k) == theirs.get(k) for k in _AGREE_KEYS)

        got = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

        verdict = str(got.get("verdict", ""))
        summary = json.dumps({"verdict": verdict, "why": str(got.get("why", ""))[:300], "rkey": post_id,
                              "cid": str(got.get("cid", "")), "evidence": str(got.get("evidence", "")), "by": wallet})
        b.last_check = summary
        if verdict == _VALID:
            b.status = "posted"
            b.creator_wallet = wallet
            b.post_rkey = post_id
            b.post_cid = str(got.get("cid", ""))
            b.posted_at = u256(int(got.get("ts", 0)))
            self.used_posts[post_key] = bond_id
        self.bonds[bond_id] = b
        return json.dumps({"ok": verdict == _VALID, "verdict": verdict, "why": got.get("why", ""),
                           "evidence": got.get("evidence", "")})

    @gl.public.write
    def settle_hold(self, bond_id: u256) -> str:
        assert bond_id in self.bonds, "not found"
        b = self.bonds[bond_id]
        assert b.status == "posted", "wrong state"
        assert _now_epoch_seconds() >= int(b.posted_at) + int(b.hold_seconds), "the hold period is still running"

        b_mem = gl.storage.copy_to_memory(b)
        did = b_mem.creator_did
        terms = _split_list(b_mem.terms)
        rkey = b_mem.post_rkey
        expected_cid = b_mem.post_cid
        memo = memo_token(bond_id, b_mem.creator_wallet)

        def leader_fn():
            return check_hold(did, rkey, memo, terms, expected_cid)

        def validator_fn(leaders_res) -> bool:
            if not isinstance(leaders_res, gl.vm.Return):
                return False
            theirs = leaders_res.calldata
            if not isinstance(theirs, dict) or theirs.get("verdict") not in _HOLD_VERDICTS:
                return False
            try:
                mine = leader_fn()
            except Exception:
                return False
            return all(mine.get(k) == theirs.get(k) for k in _AGREE_KEYS)

        got = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

        verdict = str(got.get("verdict", ""))
        reward = int(b.reward)
        if verdict == _HELD:
            b.status = "paid"
            b.note = "the post stayed up for the whole hold"
            self.bonds[bond_id] = b
            self._credit(b.creator_wallet, reward)
        elif verdict in (_REMOVED, _ALTERED):
            b.status = "refunded_removed"
            b.note = "the post was " + ("taken down" if verdict == _REMOVED else "changed") + " during the hold"
            self.bonds[bond_id] = b
            self._credit(b.sponsor.as_hex, reward)
        else:
            return json.dumps({"ok": False, "verdict": verdict, "why": got.get("why", "")})
        return json.dumps({"ok": True, "verdict": verdict, "why": got.get("why", ""), "evidence": got.get("evidence", "")})

    # ------------------------------------------------------------------ views

    def _bond_json(self, bond_id) -> dict:
        b = self.bonds[bond_id]
        posted = int(b.posted_at)
        hold = int(b.hold_seconds)
        return {
            "bond_id": int(b.bond_id), "sponsor": b.sponsor.as_hex.lower(), "creator_did": b.creator_did,
            "terms": _split_list(b.terms), "reward": int(b.reward), "deadline": int(b.deadline),
            "hold_seconds": hold, "status": b.status, "creator_wallet": b.creator_wallet,
            "post_rkey": b.post_rkey, "post_cid": b.post_cid, "posted_at": posted,
            "verify_until": int(b.deadline) + _VERIFY_GRACE,
            "hold_ends": posted + hold if posted > 0 else 0,
            "force_close_after": posted + hold + _SETTLE_WINDOW if posted > 0 else 0,
            "last_check": json.loads(b.last_check) if b.last_check else None, "note": b.note,
        }

    @gl.public.view
    def get_bond(self, bond_id: u256) -> str:
        assert bond_id in self.bonds, "not found"
        return json.dumps(self._bond_json(bond_id))

    @gl.public.view
    def list_bonds(self, start: u256, count: u256) -> str:
        total = int(self.next_id) - 1
        want = min(20, max(1, int(count)))
        pos = total - int(start)
        items = []
        while pos >= 1 and len(items) < want:
            items.append(self._bond_json(u256(pos)))
            pos -= 1
        return json.dumps({"total": total, "items": items})

    @gl.public.view
    def bonds_of_sponsor(self, address: str) -> str:
        return json.dumps({"ids": [int(i) for i in _split_list(self.by_sponsor.get(address.strip().lower(), ""))]})

    @gl.public.view
    def bonds_for_did(self, did: str) -> str:
        return json.dumps({"ids": [int(i) for i in _split_list(self.by_did.get(did.strip(), ""))]})

    @gl.public.view
    def memo_for(self, bond_id: u256, wallet: str) -> str:
        return json.dumps({"memo": memo_token(bond_id, wallet)})

    @gl.public.view
    def get_pending_balance(self, address: str) -> str:
        key = address.strip().lower()
        return json.dumps({"address": key, "pending_balance": int(self.pending.get(key, u256(0)))})

    @gl.public.view
    def policy(self) -> str:
        return json.dumps({
            "sources": {"indexer": _APPVIEW, "directory": _PLC, "repository": "the account's Bluesky-run data server"},
            "min_deadline_ahead": _MIN_DEADLINE_AHEAD, "min_hold": _MIN_HOLD, "verify_grace": _VERIFY_GRACE,
            "settle_window": _SETTLE_WINDOW, "max_terms": _MAX_TERMS,
            "retry": "UNREADABLE, SPLIT and MISSING change nothing; anybody may ask again",
        })
