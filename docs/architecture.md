# Architecture

Plainsight is a reward escrow whose release depends on a public Bluesky post existing, matching rules fixed in advance, and still existing after a hold.

## Boundary

Creator calls `verify_post` -> every validator reads the post from two Bluesky systems -> web reads -> verdict, reason, record id, indexed time and evidence digest must match exactly -> bond state update -> credited balance -> `claim()` moves the money.

| Part | Owns |
|---|---|
| Frontend (`src/`) | Forms, wallet connection, reading state, the in-app test guide |
| Contract (`contracts/plainsight.py`) | Bond terms (locked at creation), memo derivation, the verdict rule, funds and exits |
| External sources | The post, served by Bluesky's indexer and by the account's data server |

## Evidence sources

| Host | URL pattern | Fetch method | Deciding field |
|---|---|---|---|
| public.api.bsky.app | `/xrpc/app.bsky.feed.getPosts?uris=at://<did>/app.bsky.feed.post/<rkey>` | web.get | author DID, cid, text, no `reply`, `indexedAt` |
| plc.directory | `/<did>` | web.get | data-server address; must be `bsky.social` or `*.host.bsky.network` |
| the account's data server | `/xrpc/com.atproto.repo.getRecord?repo=<did>&collection=app.bsky.feed.post&rkey=<rkey>` | web.get | author, cid, text, no `reply` |

The DID comes from the bond. The claimant supplies only the record key, which must be 13 characters from the base32-sortable alphabet. No URL is ever taken from a caller, and the data server is accepted only if Bluesky runs it, so a creator cannot host the evidence themselves.

Each source is reduced to the same facts and judged by the same function. They must agree on verdict, reason, record id (cid) and text, or the result is `SPLIT` and nothing changes.

## Why a retention check

A post that is deleted after payment defeats the point of a disclosure. The hold period makes the creator keep it up, and the second read is a fresh consensus round: it compares the record id recorded at verification with what both sources show now. A replaced record (same key, new cid) counts as altered.

## Clock

The creator's own `createdAt` is never used. The indexer's `indexedAt` decides whether the post was on time, and the contract's own clock (the transaction datetime) decides whether windows have opened.

## Money

`create_bond` holds the reward. Settlement only credits `pending[address]`; `claim()` reads the balance, writes zero, then transfers. Exits:

| Situation | Exit |
|---|---|
| No compliant post verified by deadline + 30 min | Sponsor `reclaim` |
| Post verified, hold settles `HELD` | Creator credited |
| Post removed or altered during the hold | Sponsor credited |
| Hold cannot be settled for 24 h after it ends | Anyone `force_close`: even split, remainder to the sponsor |

## Trust limits

- Both sources are Bluesky systems (repository host and indexer), not two companies. If both reported the same false record the verdict would follow them.
- Only Bluesky-hosted `did:plc` accounts are supported; others are reported `UNSUPPORTED`.
- The contract checks that terms appear. It does not judge what a post says.
