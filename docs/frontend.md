# Frontend

React 18 + Vite + TypeScript, `genlayer-js` ^1.1.7 (resolved 1.2.0), `viem` for `parseEther`/`formatEther`.

## SDK rules followed

- Chain from `genlayer-js/chains` (`studionet`); `TransactionStatus` from `genlayer-js/types`.
- Write client `account` is the plain wallet address; `createAccount()` is not used. `provider: window.ethereum`. `ensureChain()` runs before every write and the client tries `connect('studionet')` defensively.
- `writeContract` always sends `value` (the reward for `create_bond`, zero otherwise). `readContract` results are parsed from JSON.
- Receipts: `waitForTransactionReceipt` with 120 retries at 4 s. A timeout raises a `TimeoutError` carrying the hash and an explorer link. After acceptance the app reads `txExecutionResultName`; anything other than `FINISHED_WITH_RETURN`, and statuses `UNDETERMINED`, `LEADER_TIMEOUT`, `VALIDATORS_TIMEOUT`, `CANCELED`, show as failures. Results show as provisional until `FINALIZED`.
- Wallet persistence uses `eth_accounts` plus `accountsChanged`.
- No list polling. Lists and bonds refresh on demand; a 429 shows a visible rate-limit message.

## Routes

| Route | Purpose |
|---|---|
| `/` | Bond list with a progress line per bond |
| `/new` | Create a bond |
| `/bond/:id` | Terms, memo and sample post, verify, settle, reclaim, force-close |
| `/claim` | Credited balance and withdrawal |
| `/guide` | Test guide: scenario dropdown, steps by wallet, prefilled forms, resumable run id, copyable transaction log |
| `/docs` | In-app documentation |

## Test guide

Five scenarios (post stays up; missing term; copied memo; deleted during the hold; no post then reclaim). Each step is labeled with the wallet that acts and turns done only when the contract's stored state shows its result. A run id is kept in `localStorage` and in the `?run=` link so it can be resumed; Refresh, New run and Clear are provided. The log lists action, status, execution result and transaction hash and can be copied.

## Config

`src/config/chains.ts` holds the contract address as a single plain constant (empty until deployed) and the StudioNet chain parameters.
