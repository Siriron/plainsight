<div align="center">

<img src="./public/logo.png" width="88" alt="Plainsight logo" />

# Plainsight

### A reward for a disclosed Bluesky post, paid only if the post stays up.

<br />

![Status](https://img.shields.io/badge/status-contract%20deployed-yellow?style=flat-square)
![Network](https://img.shields.io/badge/network-StudioNet-blue?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-lightgrey?style=flat-square)
![Stack](https://img.shields.io/badge/stack-React%20%2B%20Vite%20%2B%20GenVM-2b5a86?style=flat-square)

<br />

**Live App: not deployed yet** &nbsp;·&nbsp; **[Documentation](./docs/architecture.md)** &nbsp;·&nbsp; **[Smart Contract](./contracts/plainsight.py)**

</div>

<br />

---

## What this is

A sponsor locks a reward against one Bluesky account and a few required terms such as `#ad` and the brand's handle. The creator publishes a post that carries those terms and a memo token, and asks GenLayer validators to verify it. After a hold period the validators read the post again: if it is still there, unchanged, the creator is paid; if it was taken down, the sponsor is refunded. Nothing in the verdict is judged by a model; every rule is code over what two Bluesky systems report.

<br />

<div align="center">

| | |
|---|---|
| **Concept** | Escrow for disclosed posts with a retention check |
| **Consensus need** | The sponsor gains from a false "not posted" or "taken down"; the creator gains from a false "posted" or "still up". Neither picks the evidence. |
| **Evidence source** | The post, read by every validator from Bluesky's indexer and from the account's own data server |
| **Network** | StudioNet (temporary test network; see Status) |

</div>

<br />

---

## How it works

**Boundary.** Creator calls `verify_post` -> every validator reads the post from two Bluesky systems -> web reads -> verdict, reason, record id, indexed time and evidence digest must match exactly -> bond becomes `posted` (later `paid` or refunded) -> credited balance, withdrawn with `claim()`.

- **Frontend owns:** forms, wallet connection, reading state, the in-app test guide
- **Contract owns:** the bond terms (locked at creation), memo derivation, the verdict rule, the money and every exit path
- **External sources own:** the post itself; validators re-fetch and compare it

**Evidence sources** (if the last column cannot be filled, the source cannot settle the claim):

| Host | URL pattern | Fetch method | Deciding field |
|---|---|---|---|
| public.api.bsky.app | `/xrpc/app.bsky.feed.getPosts?uris=at://<did>/app.bsky.feed.post/<rkey>` | web.get | author DID, cid, text, no `reply`, `indexedAt` (the indexer's own clock) |
| plc.directory | `/<did>` | web.get | the account's data-server address, which must be Bluesky-run |
| the account's data server | `/xrpc/com.atproto.repo.getRecord?repo=<did>&collection=app.bsky.feed.post&rkey=<rkey>` | web.get | author, cid, text, no `reply` |

1. The sponsor calls `create_bond` with the creator's `did:plc`, up to five terms, a deadline and a hold. All of it is locked.
2. The creator reads their memo (`memo_for`), publishes a top-level post with every term and the memo, and calls `verify_post(bond_id, rkey)`.
3. After the hold, anyone calls `settle_hold`: `HELD` credits the creator, `REMOVED` or `ALTERED` credits the sponsor. Unclear reads (`SPLIT`, `UNREADABLE`) change nothing and can be retried.
4. If nothing is verified in time the sponsor calls `reclaim`; if a hold cannot be settled, anyone can call `force_close` for an even split. `claim()` withdraws credited balances.

<br />

<details>
<summary><b>The verdicts</b></summary>
<br />

`verify_post`: `VALID`, `INVALID` (wrong author, a reply, missing memo, missing term, indexed late), `MISSING`, `SPLIT`, `UNREADABLE`, `UNSUPPORTED` (the account's data server is not run by Bluesky). Only `VALID` changes the bond.

`settle_hold`: `HELD`, `REMOVED`, `ALTERED`, `SPLIT`, `UNREADABLE`. Only the first three change the bond.

Every value above is produced by a named branch of the contract and exercised by a test.

</details>

<br />

---

## Deployed contracts

<div align="center">

| Network | Address | Explorer |
|---|---|---|
| StudioNet | `0x2910410144bec720e0323de8C86A476E7c617aAE` | [View](https://explorer-studio.genlayer.com/address/0x2910410144bec720e0323de8C86A476E7c617aAE) |

StudioNet is a temporary test network: deployed addresses may not survive resets. The repository tests below are the proof of behavior, not the address.

</div>

<br />

---

## Quick start

```bash
npm install
npm run dev
```

Run the contract tests (they execute the real contract under the GenVM SDK in direct mode):

```bash
pip install "genlayer-test==0.29.2" genvm-linter
genvm-lint check contracts/plainsight.py
genvm-lint typecheck contracts/plainsight.py
pytest tests -q -p no:cacheprovider
python check_frontend_vs_schema.py contracts/plainsight.py src
```

The tests pin GenVM v0.2.16 (`sdk_version` in every deploy). Unpinned, `genlayer-test` resolves GitHub's latest GenVM release, which can be a release candidate whose bundle is not published.

The contract address is one constant in `src/config/chains.ts`. Full steps: [`docs/deployment.md`](./docs/deployment.md)

<br />

---

## Project structure

```
contracts/plainsight.py            The GenVM contract
tests/test_plainsight.py           Direct-mode tests that execute the real contract
pytest.ini                         Makes unused test mocks fail the suite
check_frontend_vs_schema.py        Checks every frontend call against the contract's real ABI
.github/workflows/ci.yml           Lint, typecheck, tests and build on every push
src/                               React + Vite app (bonds, create, bond detail, claim, test guide, docs)
docs/                              architecture.md, deployment.md, contracts.md, frontend.md
LICENSE                            MIT
```

<br />

---

## Status

<div align="center">

![Tested](https://img.shields.io/badge/contract%20rules%20in%20direct%20mode-140%20tests-brightgreen?style=flat-square)
![Untested](https://img.shields.io/badge/live%20network%20and%20real%20validators-untested-yellow?style=flat-square)

</div>

140 tests pass with `pytest tests -q -p no:cacheprovider` on GenVM v0.2.16; `genvm-lint check`, `genvm-lint typecheck` and `npm run build` pass. The tests execute the real contract with Bluesky's responses mocked. They prove the rules, the validators' exact-agreement check, every verdict, the money paths with exact amounts, the bounded exits and the guards. They do not prove how the live Bluesky services answer, how real validators behave, or multi-node timing. The contract is deployed to StudioNet at the address above, but I did not exercise it there: the app has not been run against StudioNet and the interface has not been opened in a browser here.

<br />

---

<div align="center">

Built on [GenLayer](https://genlayer.com) · [Portal submission](https://portal.genlayer.foundation/)

</div>
