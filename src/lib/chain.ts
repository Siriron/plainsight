import { createClient } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';
import { TransactionStatus } from 'genlayer-js/types';
import { STUDIONET } from '../config/chains';

export const readClient = createClient({ chain: studionet });

export class TimeoutError extends Error {
  txHash: string;
  isTimeout = true;
  constructor(hash: string, explorer: string) {
    super(`Consensus is taking longer than expected. The transaction was submitted; check it directly: ${explorer}`);
    this.txHash = hash;
  }
}

export async function ensureChain(): Promise<void> {
  const eth = window.ethereum;
  if (!eth) return;
  try {
    await eth.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: STUDIONET.chainId }] });
  } catch (err: any) {
    if (err && err.code === 4902) {
      await eth.request({ method: 'wallet_addEthereumChain', params: [STUDIONET] });
      await eth.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: STUDIONET.chainId }] });
    } else if (err && err.code === -32002) {
      await new Promise((r) => setTimeout(r, 3000));
    } else {
      throw err;
    }
  }
}

export async function writeClient(account: string) {
  await ensureChain();
  // The account is the plain wallet address; createAccount() expects a private key and must not be used here.
  const client = createClient({ chain: studionet, account: account as `0x${string}`, provider: window.ethereum });
  if (typeof (client as any).connect === 'function') {
    try {
      await (client as any).connect('studionet');
    } catch {
      /* the wallet is already on StudioNet */
    }
  }
  return client;
}

export type Outcome = {
  hash: string;
  status: string;
  execution: string;
  ok: boolean;
  provisional: boolean;
};

const BAD_STATUS = new Set(['UNDETERMINED', 'LEADER_TIMEOUT', 'VALIDATORS_TIMEOUT', 'CANCELED']);

export async function settleReceipt(client: any, hash: string, explorer: string): Promise<Outcome> {
  let receipt: any;
  try {
    receipt = await client.waitForTransactionReceipt({
      hash,
      status: TransactionStatus.ACCEPTED,
      retries: 120,
      interval: 4000,
    });
  } catch {
    throw new TimeoutError(hash, explorer);
  }
  const status = String(receipt?.statusName ?? receipt?.status ?? 'ACCEPTED');
  const execution = String(receipt?.txExecutionResultName ?? 'UNKNOWN');
  const executionFailed = execution !== 'UNKNOWN' && execution !== 'FINISHED_WITH_RETURN';
  const ok = !BAD_STATUS.has(status) && !executionFailed;
  return { hash, status, execution, ok, provisional: status !== 'FINALIZED' };
}

export function friendly(err: unknown): string {
  const raw = err instanceof Error ? err.message : String(err);
  if (/429|-32429|rate limit/i.test(raw)) return 'StudioNet is rate-limiting this connection. Wait a minute and retry.';
  if (/user rejected|denied/i.test(raw)) return 'The wallet request was rejected.';
  return raw.length > 400 ? raw.slice(0, 400) + '…' : raw;
}
