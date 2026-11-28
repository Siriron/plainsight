"""Direct-mode tests that execute the real Plainsight contract under the GenVM SDK (v0.2.16).

The outside world is mocked: Bluesky's indexer, plc.directory and the account's data server. Nothing here proves how the
live network behaves; it proves the contract's rules, the validators' agreement rule, the money paths and the guards.

    pip install "genlayer-test==0.29.2" genvm-linter
    pytest tests -q -p no:cacheprovider
"""
import calendar
import datetime
import hashlib
import json
import sys

import pytest

CONTRACT = "contracts/plainsight.py"
SDK_VERSION = "v0.2.16"

DID = "did:plc:ewvi7nxzyoun6zhxrhs64oiz"
OTHER_DID = "did:plc:ragtjsm2j2vknwkz3zp4oxrd"
RKEY = "3kkz2bsvbpk2e"
RKEY2 = "3kkz2bsvbpk2f"
PDS = "morel.us-east.host.bsky.network"
CID = "bafyreia3tbbaeyc7nehhm2s6kwbqmdmx3mnqbxf2zmnfe3ik5x4qwyhzmy"
CID2 = "bafyreib4abcdefghijklmnopqrstuvwxyz234567abcdefghijklmnopqrs"
REWARD = 1000
HOLD = 600
TERMS = "#ad\n@brandco"

NOW_ISO = "2026-11-28T10:00:00Z"
NOW = calendar.timegm(datetime.datetime(2026, 11, 28, 10, 0, 0).timetuple())
DEADLINE = NOW + 3600
INDEXED_OK = "2026-11-28T10:20:00.123Z"
INDEXED_OK_TS = NOW + 1200


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hexaddr(b):
    return "0x" + b.hex()


def raw():
    return sys.modules["genlayer.gl"].message_raw


def set_now(ts_or_iso):
    raw()["datetime"] = ts_or_iso if isinstance(ts_or_iso, str) else iso(ts_or_iso)


def uri(did=DID, rkey=RKEY):
    return "at://%s/app.bsky.feed.post/%s" % (did, rkey)


# ------------------------------------------------------------------ mocked Bluesky
def appview_body(text, did=DID, cid=CID, indexed=INDEXED_OK, reply=False, rkey=RKEY, found=True, author=None):
    if not found:
        return {"posts": []}
    rec = {"$type": "app.bsky.feed.post", "text": text, "createdAt": "2026-11-28T10:19:00.000Z"}
    if reply:
        rec["reply"] = {"root": {"uri": "x", "cid": "y"}, "parent": {"uri": "x", "cid": "y"}}
    post = {"uri": uri(did, rkey), "cid": cid, "author": {"did": author or did, "handle": "creator.bsky.social"}, "record": rec}
    if indexed is not None:
        post["indexedAt"] = indexed
    return {"posts": [post]}


def pds_body(text, did=DID, cid=CID, reply=False, rkey=RKEY, author=None):
    value = {"$type": "app.bsky.feed.post", "text": text, "createdAt": "2026-11-28T10:19:00.000Z"}
    if reply:
        value["reply"] = {"root": {"uri": "x", "cid": "y"}, "parent": {"uri": "x", "cid": "y"}}
    return {"uri": uri(author or did, rkey), "cid": cid, "value": value}


def plc_body(host=PDS, did=DID):
    return {"id": did, "service": [{"id": "#atproto_pds", "type": "AtprotoPersonalDataServer", "serviceEndpoint": "https://" + host}]}


def reset(direct_vm):
    """Drop every registered mock without the unused-mock warning (a mock used in an earlier step is not 'dead')."""
    direct_vm._web_mocks.clear()
    direct_vm._web_mocks_hit.clear()


def web(direct_vm, appview=None, plc=None, pds=None, appview_status=200, plc_status=200, pds_status=200):
    """Replace the world with one mock per host. A body of None leaves that host unmocked."""
    reset(direct_vm)
    if appview is not None:
        direct_vm.mock_web(r"public\.api\.bsky\.app", {"status": appview_status, "body": json.dumps(appview)})
    if plc is not None:
        direct_vm.mock_web(r"plc\.directory", {"status": plc_status, "body": json.dumps(plc)})
    if pds is not None:
        direct_vm.mock_web(r"host\.bsky\.network/xrpc/com\.atproto\.repo\.getRecord", {"status": pds_status, "body": json.dumps(pds)})


def good_web(direct_vm, text, **kw):
    web(direct_vm, appview_body(text, **{k: v for k, v in kw.items() if k in ("did", "cid", "indexed", "reply", "rkey")}),
        plc_body(), pds_body(text, **{k: v for k, v in kw.items() if k in ("did", "cid", "reply", "rkey")}))


NOT_FOUND = {"error": "RecordNotFound", "message": "Could not locate record"}


def gone_web(direct_vm):
    web(direct_vm, appview_body("", found=False), plc_body(), NOT_FOUND, pds_status=400)


# ------------------------------------------------------------------ fixtures
@pytest.fixture(autouse=True)
def _strict(direct_vm):
    direct_vm.strict_mocks = True
    yield


@pytest.fixture
def sent(direct_vm):
    log = []

    def hook(vm, req):
        if isinstance(req, dict) and "PostMessage" in req:
            log.append((str(req["PostMessage"]["address"]).lower(), int(req["PostMessage"]["value"])))
            return {"ok": None}
        return None

    direct_vm._gl_call_hook = hook
    return log


@pytest.fixture
def world(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, sent):
    contract = direct_deploy(CONTRACT, sdk_version=SDK_VERSION)
    set_now(NOW)
    mod = sys.modules[type(contract).__module__]

    class W:
        c = contract
        m = mod
        vm = direct_vm
        alice, bob, charlie = direct_alice, direct_bob, direct_charlie
        log = sent

        @staticmethod
        def bond(sponsor=None, did=DID, terms=TERMS, deadline=DEADLINE, hold=HOLD, reward=REWARD):
            with direct_vm.prank(sponsor or direct_alice):
                direct_vm.value = reward
                try:
                    return json.loads(contract.create_bond(did, terms, deadline, hold))
                finally:
                    direct_vm.value = 0

        @staticmethod
        def memo(bond_id, wallet=None):
            return json.loads(contract.memo_for(bond_id, hexaddr(wallet or direct_bob)))["memo"]

        @staticmethod
        def text(bond_id, wallet=None, terms=("#ad", "@brandco")):
            return "Loving this. " + " ".join(terms) + " " + W.memo(bond_id, wallet)

        @staticmethod
        def verify(bond_id=1, rkey=RKEY, who=None):
            with direct_vm.prank(who or direct_bob):
                return json.loads(contract.verify_post(bond_id, rkey))

        @staticmethod
        def settle(bond_id=1, who=None):
            with direct_vm.prank(who or direct_charlie):
                return json.loads(contract.settle_hold(bond_id))

        @staticmethod
        def get(bond_id=1):
            return json.loads(contract.get_bond(bond_id))

        @staticmethod
        def pending(wallet):
            return json.loads(contract.get_pending_balance(hexaddr(wallet)))["pending_balance"]

        @staticmethod
        def posted(bond_id=1):
            """Create nothing; verify a good post for an existing bond."""
            good_web(direct_vm, W.text(bond_id))
            out = W.verify(bond_id)
            assert out["verdict"] == "VALID", out
            return out

    return W


# ================================================================== pure helpers
@pytest.mark.parametrize("n", [0, 1, 3, 55, 56, 57, 63, 64, 65, 119, 120, 200])
def test_sha256_matches_hashlib(world, n):
    s = "a" * n
    assert world.m._sha256_hex(s) == hashlib.sha256(s.encode()).hexdigest()


def test_sha256_matches_hashlib_on_unicode(world):
    s = "ünï©ødé ✓ #ad"
    assert world.m._sha256_hex(s) == hashlib.sha256(s.encode()).hexdigest()


@pytest.mark.parametrize("text,token,expected", [
    ("so #ad here", "#ad", True), ("so #add here", "#ad", False), ("#ad", "#ad", True), ("(#ad)", "#ad", True),
    ("hey @brandco!", "@brandco", True), ("hey @brandcox", "@brandco", False), ("x@brandco", "@brandco", True),
    ("ps-abcdef0123456789.", "ps-abcdef0123456789", True), ("aps-abcdef0123456789", "ps-abcdef0123456789", False),
    ("", "#ad", False), ("#ad", "", False), ("#adx #ad", "#ad", True),
])
def test_token_matching(world, text, token, expected):
    assert world.m._has_token(text.lower(), token.lower()) is expected


@pytest.mark.parametrize("stamp", [
    "1970-01-01T00:00:00Z", "2024-02-29T12:30:45.123456Z", "2100-02-28T23:59:59Z", "2100-03-01T00:00:00Z",
    "2026-12-31T23:59:59Z", "2027-01-01T00:00:00Z", "2026-11-28T10:20:00.123Z",
])
def test_iso_to_epoch_matches_the_calendar(world, stamp):
    base = stamp.split(".")[0].rstrip("Z")
    oracle = calendar.timegm(datetime.datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").timetuple())
    assert world.m._iso_to_epoch(stamp) == oracle


@pytest.mark.parametrize("bad", ["", "nope", "2026-13-40T99:99:99Z", "1969-12-31T23:59:59Z", "2026-11-28T10:00:00+00:00", None, 17])
def test_iso_to_epoch_returns_zero_on_malformed_input(world, bad):
    assert world.m._iso_to_epoch(bad) == 0


def test_now_reads_message_datetime(world):
    set_now("2100-03-01T00:00:00Z")
    assert world.m._now_epoch_seconds() == calendar.timegm(datetime.datetime(2100, 3, 1).timetuple())


@pytest.mark.parametrize("endpoint,host", [
    ("https://bsky.social", "bsky.social"), ("https://bsky.social/", "bsky.social"),
    ("https://morel.us-east.host.bsky.network", "morel.us-east.host.bsky.network"),
    ("http://bsky.social", ""), ("https://evil.example.com", ""), ("https://bsky.social.evil.com", ""),
    ("https://evil.com/.host.bsky.network", ""), ("https://x.host.bsky.network.evil.com", ""), ("", ""), (None, ""),
])
def test_only_bluesky_run_data_servers_are_accepted(world, endpoint, host):
    assert world.m._pds_host(endpoint) == host


# ================================================================== create_bond
def test_create_bond_stores_the_locked_terms_and_returns_its_id(world):
    out = world.bond()
    assert out == {"bond_id": 1, "status": "open"}
    b = world.get(1)
    assert b["sponsor"] == hexaddr(world.alice) and b["creator_did"] == DID and b["terms"] == ["#ad", "@brandco"]
    assert (b["reward"], b["deadline"], b["hold_seconds"], b["status"]) == (REWARD, DEADLINE, HOLD, "open")
    assert b["verify_until"] == DEADLINE + 1800


def test_ids_come_from_per_address_indexes_not_the_global_counter(world):
    world.bond()
    world.bond(sponsor=world.charlie, did=OTHER_DID)
    world.bond()
    assert json.loads(world.c.bonds_of_sponsor(hexaddr(world.alice)))["ids"] == [1, 3]
    assert json.loads(world.c.bonds_of_sponsor(hexaddr(world.charlie)))["ids"] == [2]
    assert json.loads(world.c.bonds_for_did(DID))["ids"] == [1, 3]
    assert json.loads(world.c.bonds_for_did(OTHER_DID))["ids"] == [2]
    assert json.loads(world.c.bonds_of_sponsor(hexaddr(world.bob)))["ids"] == []


def test_list_bonds_is_newest_first(world):
    for _ in range(3):
        world.bond()
    page = json.loads(world.c.list_bonds(0, 20))
    assert page["total"] == 3 and [i["bond_id"] for i in page["items"]] == [3, 2, 1]
    assert [i["bond_id"] for i in json.loads(world.c.list_bonds(1, 1))["items"]] == [2]


@pytest.mark.parametrize("kw,msg", [
    ({"reward": 0}, "attach a reward"),
    ({"did": "did:web:example.com"}, "did:plc"),
    ({"did": "did:plc:SHORT"}, "did:plc"),
    ({"did": "did:plc:ewvi7nxzyoun6zhxrhs64oi1"}, "did:plc"),   # '1' is not in the base32 alphabet
    ({"terms": ""}, "between 1 and 5"),
    ({"terms": "a\nb\nc\nd\ne\nf"}, "between 1 and 5"),
    ({"terms": "x" * 41}, "term has unsupported"),
    ({"terms": "```fence"}, "term has unsupported"),
    ({"deadline": NOW + 599}, "deadline out of range"),
    ({"deadline": NOW + 91 * 86400}, "deadline out of range"),
    ({"hold": 299}, "hold period out of range"),
    ({"hold": 31 * 86400}, "hold period out of range"),
])
def test_create_bond_guards(world, kw, msg):
    with pytest.raises(AssertionError, match=msg):
        world.bond(**kw)


def test_duplicate_terms_collapse_ignoring_case(world):
    world.bond(terms="#AD\n#ad\n@brandco")
    assert world.get(1)["terms"] == ["#AD", "@brandco"]


def test_create_bond_without_a_clock_is_refused(world):
    raw()["datetime"] = "garbage"
    with pytest.raises(AssertionError, match="clock unavailable"):
        world.bond()


# ================================================================== memo
def test_memo_is_bound_to_bond_and_wallet(world):
    world.bond(); world.bond()
    a1, a2, b1 = world.memo(1, world.alice), world.memo(2, world.alice), world.memo(1, world.bob)
    assert len({a1, a2, b1}) == 3 and a1.startswith("ps-") and len(a1) == 19
    assert world.memo(1, world.bob) == b1
    want = "ps-" + hashlib.sha256(("plainsight|1|" + hexaddr(world.bob)).encode()).hexdigest()[:16]
    assert b1 == want


def test_memo_ignores_address_case(world):
    world.bond()
    lower = json.loads(world.c.memo_for(1, hexaddr(world.bob)))["memo"]
    upper = json.loads(world.c.memo_for(1, "0x" + world.bob.hex().upper()))["memo"]
    assert lower == upper


# ================================================================== verify_post: every verdict
def test_verify_valid_post_moves_the_bond_to_posted(world):
    world.bond()
    out = world.posted()
    b = world.get()
    assert out["ok"] is True and b["status"] == "posted"
    assert b["creator_wallet"] == hexaddr(world.bob) and b["post_rkey"] == RKEY and b["post_cid"] == CID
    assert b["posted_at"] == INDEXED_OK_TS and b["hold_ends"] == INDEXED_OK_TS + HOLD
    assert b["last_check"]["verdict"] == "VALID" and len(b["last_check"]["evidence"]) == 64


def test_a_record_that_names_another_author_is_invalid(world):
    """Rule 0.8: the record is checked against the DID the bond locked, even though the URL was built from it."""
    world.bond()
    t = world.text(1)
    web(world.vm, appview_body(t, author=OTHER_DID), plc_body(), pds_body(t, author=OTHER_DID))
    out = world.verify()
    assert out["verdict"] == "INVALID" and "belongs to another account" in out["why"]
    assert world.get()["status"] == "open" and world.get()["creator_wallet"] == ""


def test_a_reply_is_not_a_top_level_post(world):
    world.bond()
    good_web(world.vm, world.text(1), reply=True)
    out = world.verify()
    reason = "is a reply"
    assert out["verdict"] == "INVALID" and reason in out["why"] and out["ok"] is False
    assert world.get()["last_check"]["verdict"] == "INVALID"


def test_post_without_the_memo_is_invalid(world):
    world.bond()
    good_web(world.vm, "Loving this #ad @brandco")
    assert "memo" in world.verify()["why"]


def test_post_with_another_wallets_memo_is_invalid(world):
    """Somebody who copies a memo from a post made for another wallet does not match their own wallet."""
    world.bond()
    good_web(world.vm, world.text(1, wallet=world.charlie))
    out = world.verify(who=world.bob)
    assert out["verdict"] == "INVALID" and "memo" in out["why"]


def test_memo_made_for_another_bond_is_invalid(world):
    world.bond(); world.bond()
    good_web(world.vm, world.text(2))
    assert world.verify(1)["verdict"] == "INVALID"


@pytest.mark.parametrize("terms,missing", [(("@brandco",), "#ad"), (("#ad",), "@brandco"), (("#add", "@brandcox"), "#ad")])
def test_every_required_term_must_appear(world, terms, missing):
    world.bond()
    good_web(world.vm, world.text(1, terms=terms))
    out = world.verify()
    assert out["verdict"] == "INVALID" and "missing the required term: " + missing in out["why"]


def test_a_post_indexed_after_the_deadline_is_invalid(world):
    world.bond()
    late = iso(DEADLINE + 5)
    good_web(world.vm, world.text(1), indexed=late)
    out = world.verify()
    assert out["verdict"] == "INVALID" and "after the deadline" in out["why"]
    assert world.get()["status"] == "open"


def test_a_post_indexed_exactly_at_the_deadline_is_valid(world):
    world.bond()
    good_web(world.vm, world.text(1), indexed=iso(DEADLINE))
    assert world.verify()["verdict"] == "VALID"


def test_creator_cannot_backdate_the_post_the_indexers_clock_decides(world):
    world.bond()
    late = iso(DEADLINE + 60)
    body = appview_body(world.text(1), indexed=late)
    body["posts"][0]["record"]["createdAt"] = "2026-11-28T10:01:00.000Z"      # an early, self-declared time
    web(world.vm, body, plc_body(), pds_body(world.text(1)))
    assert world.verify()["verdict"] == "INVALID"


def test_verification_may_run_inside_the_grace_if_the_post_was_on_time(world):
    world.bond()
    set_now(DEADLINE + 1500)
    good_web(world.vm, world.text(1))
    assert world.verify()["verdict"] == "VALID"


def test_missing_post_changes_nothing(world):
    world.bond()
    gone_web(world.vm)
    out = world.verify()
    assert out["verdict"] == "MISSING" and world.get()["status"] == "open"


@pytest.mark.parametrize("variant", ["cid", "text", "indexer_only", "pds_only"])
def test_sources_that_disagree_are_a_split(world, variant):
    world.bond()
    t = world.text(1)
    if variant == "cid":
        web(world.vm, appview_body(t), plc_body(), pds_body(t, cid=CID2))
    elif variant == "text":
        web(world.vm, appview_body(t), plc_body(), pds_body(t + " edited"))
    elif variant == "indexer_only":
        web(world.vm, appview_body(t), plc_body(), NOT_FOUND, pds_status=400)
    else:
        web(world.vm, appview_body("", found=False), plc_body(), pds_body(t))
    out = world.verify()
    assert out["verdict"] == "SPLIT" and world.get()["status"] == "open"


def test_a_deactivated_account_against_a_live_indexer_is_a_split(world):
    world.bond()
    web(world.vm, appview_body(world.text(1)), {"message": "DID not registered"}, plc_status=404)
    assert world.verify()["verdict"] == "SPLIT"


@pytest.mark.parametrize("status", [403, 404, 429, 500, 503])
def test_http_errors_from_the_indexer_are_unreadable_never_evidence(world, status):
    """Regression guard for the status_code bug: an error response must not be read as the post, even with a valid-looking body."""
    world.bond()
    world.vm.strict_mocks = False
    web(world.vm, appview_body(world.text(1)), plc_body(), pds_body(world.text(1)), appview_status=status)
    out = world.verify()
    assert out["verdict"] == "UNREADABLE" and world.get()["status"] == "open"


@pytest.mark.parametrize("which", ["plc", "pds"])
@pytest.mark.parametrize("status", [403, 500])
def test_http_errors_from_the_account_side_are_unreadable(world, which, status):
    world.bond()
    world.vm.strict_mocks = False
    t = world.text(1)
    kw = {"plc_status": status} if which == "plc" else {"pds_status": status}
    web(world.vm, appview_body(t), plc_body(), pds_body(t), **kw)
    assert world.verify()["verdict"] == "UNREADABLE"


def test_unmocked_hosts_are_unreadable(world):
    world.bond()
    world.vm.strict_mocks = False
    assert world.verify()["verdict"] == "UNREADABLE"


def test_indexer_without_a_time_is_unreadable(world):
    world.bond()
    t = world.text(1)
    web(world.vm, appview_body(t, indexed=None), plc_body(), pds_body(t))
    assert world.verify()["verdict"] == "UNREADABLE"


def test_a_data_server_not_run_by_bluesky_is_unsupported(world):
    world.bond()
    world.vm.strict_mocks = False
    web(world.vm, appview_body(world.text(1)), plc_body(host="pds.example.com"))
    out = world.verify()
    assert out["verdict"] == "UNSUPPORTED" and world.get()["status"] == "open"


def test_the_claimant_cannot_steer_the_fetch_url(world):
    """The only claimant input is the rkey, which must be 13 base32-sortable characters."""
    world.bond()
    for bad in ["", "short", "../../etc/passwd", "3kkz2bsvbpk2E", "3kkz2bsvbpk2e/", "https://evil.example/x", "3kkz2bsvbpk2e?x=1"]:
        with pytest.raises(AssertionError, match="invalid rkey"):
            world.verify(rkey=bad)


def test_only_the_two_bluesky_hosts_and_the_directory_are_read(world):
    world.bond()
    hits = []
    world.vm.strict_mocks = False
    orig = world.vm.mock_web
    good_web(world.vm, world.text(1))
    world.verify()
    patterns = [p.pattern for p, _ in world.vm._web_mocks]
    assert patterns == [r"public\.api\.bsky\.app", r"plc\.directory", r"host\.bsky\.network/xrpc/com\.atproto\.repo\.getRecord"]


# ================================================================== verify_post: guards
def test_verify_guards(world):
    world.bond()
    with pytest.raises(AssertionError, match="not found"):
        world.verify(99)
    with pytest.raises(AssertionError, match="sponsor cannot claim"):
        world.verify(who=world.alice)
    set_now(DEADLINE + 1801)
    with pytest.raises(AssertionError, match="verification window closed"):
        world.verify()


def test_a_posted_bond_cannot_be_verified_again(world):
    world.bond(); world.posted()
    with pytest.raises(AssertionError, match="wrong state"):
        world.verify()


def test_one_post_fills_one_bond(world):
    world.bond(); world.bond(sponsor=world.charlie)
    world.posted(1)
    with pytest.raises(AssertionError, match="post already used"):       # refused before any network read
        world.verify(2)


# ================================================================== validators (the consensus rule)
def leader_result(world, **over):
    d = world.m
    memo = world.memo(1)
    ev = d._digest(DID, RKEY, "VALID", CID, INDEXED_OK_TS, memo, d._sha256_hex(world.text(1)))
    base = {"verdict": "VALID", "why": "the post carries the memo and every required term", "cid": CID, "ts": INDEXED_OK_TS, "evidence": ev}
    base.update(over)
    return base


def test_validator_agrees_when_everything_matches(world):
    world.bond(); world.posted()
    assert world.vm.run_validator() is True


def test_validator_agrees_with_the_exact_leader_result(world):
    world.bond(); world.posted()
    assert world.vm.run_validator(leader_result=leader_result(world)) is True


@pytest.mark.parametrize("field,value", [
    ("verdict", "INVALID"), ("why", "something else"), ("cid", CID2), ("ts", INDEXED_OK_TS + 1), ("evidence", "0" * 64),
])
def test_validator_rejects_a_leader_that_differs_in_any_one_field(world, field, value):
    """Zero tolerance: nothing in this contract is a score, so no field gets a tolerance band."""
    world.bond(); world.posted()
    assert world.vm.run_validator(leader_result=leader_result(world, **{field: value})) is False


def test_validator_rejects_a_verdict_outside_the_set(world):
    world.bond(); world.posted()
    assert world.vm.run_validator(leader_result=leader_result(world, verdict="MAYBE")) is False


def test_validator_rejects_a_leader_that_errored(world):
    world.bond(); world.posted()
    assert world.vm.run_validator(leader_error=Exception("boom")) is False


def test_validator_that_sees_the_post_gone_rejects_a_valid_leader(world):
    world.bond(); world.posted()
    reset(world.vm)
    gone_web(world.vm)
    assert world.vm.run_validator() is False


def test_validator_that_cannot_read_rejects_a_valid_leader(world):
    world.bond(); world.posted()
    reset(world.vm)
    world.vm.strict_mocks = False
    assert world.vm.run_validator() is False


def test_validator_that_reads_a_different_indexed_time_rejects(world):
    world.bond(); world.posted()
    reset(world.vm)
    t = world.text(1)
    web(world.vm, appview_body(t, indexed=iso(INDEXED_OK_TS + 1)), plc_body(), pds_body(t))
    assert world.vm.run_validator() is False


def test_no_storage_object_crosses_into_the_nondet_closure(world):
    world.vm.check_pickling = True
    world.bond(); world.posted()
    assert world.vm.run_validator() is True


# ================================================================== settle_hold
def test_hold_must_elapse_before_settling(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD - 1)
    with pytest.raises(AssertionError, match="hold period is still running"):
        world.settle()


def test_a_post_that_stays_up_pays_the_creator_exactly_the_reward(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    good_web(world.vm, world.text(1))
    out = world.settle()
    assert out["verdict"] == "HELD" and out["ok"] is True
    assert world.get()["status"] == "paid"
    assert world.pending(world.bob) == REWARD and world.pending(world.alice) == 0
    with world.vm.prank(world.bob):
        assert json.loads(world.c.claim()) == {"claimed": REWARD}
    assert world.log == [(hexaddr(world.bob), REWARD)]
    assert world.pending(world.bob) == 0


def test_a_removed_post_refunds_the_sponsor(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD + 5)
    reset(world.vm); gone_web(world.vm)
    out = world.settle()
    assert out["verdict"] == "REMOVED"
    assert world.get()["status"] == "refunded_removed" and "taken down" in world.get()["note"]
    assert world.pending(world.alice) == REWARD and world.pending(world.bob) == 0


def test_a_replaced_record_with_a_new_cid_refunds_the_sponsor(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    reset(world.vm)
    t = world.text(1)
    web(world.vm, appview_body(t, cid=CID2), plc_body(), pds_body(t, cid=CID2))
    assert world.settle()["verdict"] == "ALTERED"
    assert world.get()["status"] == "refunded_removed" and "changed" in world.get()["note"]
    assert world.pending(world.alice) == REWARD


def test_a_record_edited_to_drop_a_term_refunds_the_sponsor(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    reset(world.vm)
    t = "Loving this " + world.memo(1)
    web(world.vm, appview_body(t), plc_body(), pds_body(t))
    assert world.settle()["verdict"] == "ALTERED"


@pytest.mark.parametrize("variant,verdict", [("split", "SPLIT"), ("unreadable", "UNREADABLE"), ("indexer_500", "UNREADABLE")])
def test_unclear_holds_change_nothing_and_can_be_asked_again(world, variant, verdict):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    reset(world.vm)
    world.vm.strict_mocks = False
    t = world.text(1)
    if variant == "split":
        web(world.vm, appview_body("", found=False), plc_body(), pds_body(t))
    elif variant == "indexer_500":
        web(world.vm, appview_body(t), plc_body(), pds_body(t), appview_status=500)
    out = world.settle()
    assert out["verdict"] == verdict and out["ok"] is False
    assert world.get()["status"] == "posted" and world.pending(world.bob) == 0 and world.pending(world.alice) == 0
    reset(world.vm); good_web(world.vm, t)           # asked again later: the network is back
    assert world.settle()["verdict"] == "HELD"


def test_settle_twice_is_rejected(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    good_web(world.vm, world.text(1)); world.settle()
    with pytest.raises(AssertionError, match="wrong state"):
        world.settle()


def test_settle_on_an_open_bond_is_rejected(world):
    world.bond()
    with pytest.raises(AssertionError, match="wrong state"):
        world.settle()


def test_hold_validators_agree_and_reject_wide_swings(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    good_web(world.vm, world.text(1)); world.settle()
    assert world.vm.run_validator() is True
    reset(world.vm); gone_web(world.vm)
    assert world.vm.run_validator() is False


# ================================================================== bounded exits and money
def test_sponsor_reclaims_after_the_window_if_nothing_was_verified(world):
    world.bond()
    with world.vm.prank(world.alice):
        with pytest.raises(AssertionError, match="still open"):
            world.c.reclaim(1)
    set_now(DEADLINE + 1801)
    with world.vm.prank(world.bob):
        with pytest.raises(AssertionError, match="only the sponsor"):
            world.c.reclaim(1)
    with world.vm.prank(world.alice):
        assert json.loads(world.c.reclaim(1))["credited"] == REWARD
        assert json.loads(world.c.claim()) == {"claimed": REWARD}
    assert world.log == [(hexaddr(world.alice), REWARD)]
    assert world.get()["status"] == "expired"
    with pytest.raises(AssertionError, match="wrong state"):
        world.verify()                                       # and the creator can no longer verify


def test_sponsor_cannot_reclaim_a_posted_bond(world):
    world.bond(); world.posted()
    set_now(DEADLINE + 10 * 86400)
    with world.vm.prank(world.alice):
        with pytest.raises(AssertionError, match="wrong state"):
            world.c.reclaim(1)


def test_force_close_splits_evenly_when_the_hold_never_settles(world):
    world.bond(reward=1001); world.posted()
    set_now(INDEXED_OK_TS + HOLD + 86400 - 1)
    with pytest.raises(AssertionError, match="settle window is still open"):
        world.c.force_close(1)
    set_now(INDEXED_OK_TS + HOLD + 86400)
    out = json.loads(world.c.force_close(1))
    assert out == {"bond_id": 1, "status": "closed_split", "creator": 500, "sponsor": 501}
    assert world.pending(world.bob) == 500 and world.pending(world.alice) == 501
    with pytest.raises(AssertionError, match="wrong state"):
        world.c.force_close(1)
    with pytest.raises(AssertionError, match="wrong state"):
        world.settle()


def test_force_close_on_an_open_bond_is_rejected(world):
    world.bond()
    with pytest.raises(AssertionError, match="wrong state"):
        world.c.force_close(1)


def test_claim_with_nothing_owed_reverts(world):
    with world.vm.prank(world.bob):
        with pytest.raises(AssertionError, match="nothing to claim"):
            world.c.claim()


def test_a_third_party_cannot_claim_someone_elses_balance(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    good_web(world.vm, world.text(1)); world.settle()
    with world.vm.prank(world.charlie):
        with pytest.raises(AssertionError, match="nothing to claim"):
            world.c.claim()
    assert world.pending(world.bob) == REWARD


def test_claim_zeroes_before_paying_so_a_second_claim_fails(world):
    world.bond(); world.posted()
    set_now(INDEXED_OK_TS + HOLD)
    good_web(world.vm, world.text(1)); world.settle()
    with world.vm.prank(world.bob):
        world.c.claim()
        with pytest.raises(AssertionError, match="nothing to claim"):
            world.c.claim()
    assert world.log == [(hexaddr(world.bob), REWARD)]


def test_three_bonds_end_three_ways_and_every_unit_is_accounted_for(world):
    """Paid, refunded after removal, expired: the credits add up to exactly what was locked."""
    rewards = [700, 900, 1100]
    world.bond(reward=rewards[0])                                   # 1: paid
    world.bond(reward=rewards[1], did=OTHER_DID)                    # 2: removed
    world.bond(reward=rewards[2], deadline=NOW + 700)               # 3: expires
    good_web(world.vm, world.text(1)); assert world.verify(1)["verdict"] == "VALID"
    reset(world.vm)
    good_web(world.vm, world.text(2), did=OTHER_DID); assert world.verify(2, who=world.bob)["verdict"] == "VALID"
    set_now(INDEXED_OK_TS + HOLD)
    reset(world.vm); good_web(world.vm, world.text(1))
    assert world.settle(1)["verdict"] == "HELD"
    reset(world.vm)
    web(world.vm, appview_body("", did=OTHER_DID, found=False), plc_body(did=OTHER_DID), NOT_FOUND, pds_status=400)
    assert world.settle(2)["verdict"] == "REMOVED"
    set_now(NOW + 700 + 1801 + 1)
    with world.vm.prank(world.alice):
        world.c.reclaim(3)
    assert world.pending(world.bob) == 700
    assert world.pending(world.alice) == 900 + 1100
    assert world.pending(world.bob) + world.pending(world.alice) == sum(rewards)
    assert [world.get(i)["status"] for i in (1, 2, 3)] == ["paid", "refunded_removed", "expired"]


def test_revert_restores_state_so_a_failed_attempt_can_be_retried(world):
    world.bond()
    snap = world.vm.snapshot()
    good_web(world.vm, world.text(1))
    assert world.verify()["verdict"] == "VALID"
    world.vm.revert(snap)
    assert world.get()["status"] == "open"
    reset(world.vm)
    gone_web(world.vm)
    assert world.verify()["verdict"] == "MISSING"


def test_get_bond_unknown_reverts(world):
    with pytest.raises(AssertionError, match="not found"):
        world.c.get_bond(5)


def test_policy_names_the_sources_and_windows(world):
    p = json.loads(world.c.policy())
    assert p["sources"]["indexer"] == "https://public.api.bsky.app" and p["verify_grace"] == 1800 and p["settle_window"] == 86400
