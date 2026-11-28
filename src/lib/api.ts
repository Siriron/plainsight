import { parseEther } from 'viem';
import { CONTRACT_ADDRESS, txUrl } from '../config/chains';
import { readClient, settleReceipt, writeClient, type Outcome } from './chain';

const ADDR = () => CONTRACT_ADDRESS as `0x${string}`;
const parse = (raw: unknown) => JSON.parse(String(raw));

export type Check = { verdict: string; why: string; rkey: string; cid: string; evidence: string; by: string };
export type Bond = {
  bond_id: number;
  sponsor: string;
  creator_did: string;
  terms: string[];
  reward: number;
  deadline: number;
  hold_seconds: number;
  status: 'open' | 'posted' | 'paid' | 'refunded_removed' | 'expired' | 'closed_split';
  creator_wallet: string;
  post_rkey: string;
  post_cid: string;
  posted_at: number;
  verify_until: number;
  hold_ends: number;
  force_close_after: number;
  last_check: Check | null;
  note: string;
};

export type Policy = {
  min_deadline_ahead: number;
  min_hold: number;
  verify_grace: number;
  settle_window: number;
  max_terms: number;
};

export const reads = {
  getBond: async (id: number): Promise<Bond> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'get_bond', args: [BigInt(id)] })),
  listBonds: async (start: number, count: number): Promise<{ total: number; items: Bond[] }> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'list_bonds', args: [BigInt(start), BigInt(count)] })),
  bondsOfSponsor: async (address: string): Promise<number[]> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'bonds_of_sponsor', args: [address] })).ids,
  bondsForDid: async (did: string): Promise<number[]> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'bonds_for_did', args: [did] })).ids,
  memoFor: async (id: number, wallet: string): Promise<string> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'memo_for', args: [BigInt(id), wallet] })).memo,
  pending: async (address: string): Promise<bigint> =>
    BigInt(parse(await readClient.readContract({ address: ADDR(), functionName: 'get_pending_balance', args: [address] })).pending_balance),
  policy: async (): Promise<Policy> =>
    parse(await readClient.readContract({ address: ADDR(), functionName: 'policy', args: [] })),
};

type Logger = (action: string, outcome: Outcome | { error: string }) => void;

async function finish(client: any, hash: string, action: string, log: Logger): Promise<Outcome> {
  try {
    const out = await settleReceipt(client, hash, txUrl(hash));
    log(action, out);
    return out;
  } catch (e) {
    log(action, { error: e instanceof Error ? e.message : String(e) });
    throw e;
  }
}

export const writes = {
  createBond: async (account: string, p: { did: string; terms: string[]; rewardGen: string; deadline: number; hold: number }, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({
      address: ADDR(),
      functionName: 'create_bond',
      args: [p.did, p.terms.join('\n'), BigInt(p.deadline), BigInt(p.hold)],
      value: parseEther(p.rewardGen),
    });
    return finish(client, hash, 'create_bond', log);
  },
  verifyPost: async (account: string, id: number, rkey: string, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({ address: ADDR(), functionName: 'verify_post', args: [BigInt(id), rkey], value: BigInt(0) });
    return finish(client, hash, `verify_post #${id}`, log);
  },
  settleHold: async (account: string, id: number, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({ address: ADDR(), functionName: 'settle_hold', args: [BigInt(id)], value: BigInt(0) });
    return finish(client, hash, `settle_hold #${id}`, log);
  },
  reclaim: async (account: string, id: number, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({ address: ADDR(), functionName: 'reclaim', args: [BigInt(id)], value: BigInt(0) });
    return finish(client, hash, `reclaim #${id}`, log);
  },
  forceClose: async (account: string, id: number, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({ address: ADDR(), functionName: 'force_close', args: [BigInt(id)], value: BigInt(0) });
    return finish(client, hash, `force_close #${id}`, log);
  },
  claim: async (account: string, log: Logger) => {
    const client = await writeClient(account);
    const hash = await client.writeContract({ address: ADDR(), functionName: 'claim', args: [], value: BigInt(0) });
    return finish(client, hash, 'claim', log);
  },
};
