# Deployment

## Contract (StudioNet)

Deployed at `0x2910410144bec720e0323de8C86A476E7c617aAE` ([explorer](https://explorer-studio.genlayer.com/address/0x2910410144bec720e0323de8C86A476E7c617aAE)). To redeploy:

1. Open GenLayer Studio (studio.genlayer.com), create a file with the contents of `contracts/plainsight.py`, and deploy it. The constructor takes no arguments.
2. Use Run and Debug to confirm one read (`policy`) and one write (`create_bond` with a small reward) before wiring the app.
3. Copy the deployed address into `src/config/chains.ts` (`CONTRACT_ADDRESS`). It is the only place the address lives.

## Frontend (Vercel)

Import the repository as a Vite project. `vercel.json` rewrites every path to `index.html`. Build command `npm run build`, output `dist`.

## Testing status

- `pytest tests -q -p no:cacheprovider`: 140 tests, GenVM v0.2.16, direct mode. They execute the real contract and mock Bluesky's three hosts. They cover every verdict, every field the validators compare changed alone, HTTP 403/404/429/500/503 handling, the money paths with exact amounts, all three exits, replay and one-post-one-bond, and a pickling check. Six planted bugs were each caught by the suite and then reverted.
- `genvm-lint check` and `typecheck` pass; `check_frontend_vs_schema.py` confirms all 13 contract methods are called by the app with the right kind.
- `npm run build` passes (TypeScript typecheck plus Vite build).
- Not verified here: the live Bluesky responses, real validators and multi-node timing, deployment, and the interface in a browser. A Run and Debug pass in Studio covers the runtime-only layer.

StudioNet is a temporary test network: deployed addresses may not survive resets. The repository tests are the proof of behavior, not the address. StudioNet also rate-limits per IP (60 requests/minute); the app polls receipts only for the user's own pending transaction.

## Evidence hosts to check once

Run one `verify_post` against a real post in Run and Debug. The hosts are `public.api.bsky.app`, `plc.directory` and the account's data server. If any is blocked for validators, the verdict will be `UNREADABLE` and nothing will change.
