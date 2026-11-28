# Contract reference

`contracts/plainsight.py`, GenVM v0.2 API, runner `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`.

## Methods

| Method | Kind | Purpose |
|---|---|---|
| `create_bond(creator_did, terms, deadline, hold_seconds)` | write, payable | Lock the reward and the terms. Terms are newline-separated, 1 to 5, each at most 40 characters. Deadline is at least 10 minutes and at most 90 days ahead; hold is 5 minutes to 30 days. Returns the bond id. |
| `verify_post(bond_id, rkey)` | write, consensus | Verify the creator's post. Caller must not be the sponsor. Open until deadline + 30 min. |
| `settle_hold(bond_id)` | write, consensus | After the hold, re-read the post. |
| `reclaim(bond_id)` | write | Sponsor exit when nothing was verified in time. |
| `force_close(bond_id)` | write | Even split when a hold is unsettled 24 h after it ends. |
| `claim()` | write | Withdraw the credited balance (pull settlement). |
| `get_bond`, `list_bonds`, `bonds_of_sponsor`, `bonds_for_did`, `memo_for`, `get_pending_balance`, `policy` | view | Read state. IDs for a new bond come from `bonds_of_sponsor`, never from a global counter. |

## Memo

`ps-` + first 16 hex characters of SHA-256 of `plainsight|<bond_id>|<wallet, lowercase hex>`, computed in integer arithmetic inside the contract. A post must contain it as a whole token. Because it depends on the wallet that will be paid, a copied post fails for every other wallet.

## Statuses

`open` -> `posted` -> `paid` | `refunded_removed` | `closed_split`; `open` -> `expired`.

## Verdicts

| Call | Verdict | Branch | Effect |
|---|---|---|---|
| `verify_post` | VALID | both sources compliant and on time | `posted` |
| | INVALID | both show a rule-breaking post (author, reply, memo, term, late) | none; reason stored |
| | MISSING | neither source shows the post | none |
| | SPLIT | sources differ in verdict, reason, cid or text | none |
| | UNREADABLE | a read failed or no indexed time | none |
| | UNSUPPORTED | data server not Bluesky-run | none |
| `settle_hold` | HELD | same cid, still compliant, both sources | creator credited |
| | REMOVED | neither source shows the post | sponsor credited |
| | ALTERED | cid or content changed | sponsor credited |
| | SPLIT / UNREADABLE | as above | none |

## Validator rule

`leader_fn` returns `{verdict, why, cid, ts, evidence}`; `validator_fn` re-reads both sources and requires every field to be equal. The fields are stable across requests because the record id and indexed time of an existing post do not change. The evidence digest is SHA-256 over host family, DID, record key, verdict, cid, indexed time, memo and text hash.

## Deliberate gaps

Bluesky-hosted accounts only; the indexer's clock is the deadline clock; no judgment of post content; no deadline automation beyond the explicit methods above; tested in direct mode with mocked web, not on the live network.
