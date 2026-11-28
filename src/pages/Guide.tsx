import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { isDeployed, txUrl } from '../config/chains';
import { reads, writes, type Bond } from '../lib/api';
import { friendly } from '../lib/chain';
import { nowSec, parseRkey, span, validDid, validRkey, when } from '../lib/format';
import { useTxLog } from '../context/TxLog';
import { useWallet } from '../context/Wallet';
import { CopyButton } from '../components/Copy';
import { PostSample } from '../components/PostSample';
import { plain, postPieces } from './Bond';

type Who = 'Sponsor wallet' | 'Creator wallet' | 'Any wallet' | 'On Bluesky';
type Kind = 'create' | 'verify' | 'settle' | 'reclaim' | 'claim' | 'offchain';
type Ctx = { b: Bond | null; pending: bigint | null };
type Step = { who: Who; kind: Kind; title: string; body: string; done: (c: Ctx) => boolean };
type Scenario = {
  id: string; name: string; blurb: string; expect: string; terms: string[]; fastDeadline?: boolean;
  omitTerm?: boolean; borrowedMemo?: boolean; steps: Step[];
};

const created = (c: Ctx) => c.b !== null;
const claimed = (c: Ctx) => c.b !== null && c.b.status !== 'open' && c.b.status !== 'posted' && c.pending === 0n;

const SCENARIOS: Scenario[] = [
  {
    id: 'happy', name: 'Post stays up, creator is paid',
    blurb: 'The full path: a compliant post, a hold, a settlement and a withdrawal.',
    expect: 'verify_post returns VALID, then settle_hold returns HELD. Bond ends "paid" and the creator wallet is credited the whole reward.',
    terms: ['#ad', '@plainsight-test'],
    steps: [
      { who: 'Sponsor wallet', kind: 'create', title: 'Create the bond', body: 'Lock a small reward against your Bluesky account.', done: created },
      { who: 'Creator wallet', kind: 'verify', title: 'Publish the post and verify it', body: 'Post the text below on the Bluesky account named in the bond, then paste its link.', done: (c) => !!c.b && c.b.status !== 'open' },
      { who: 'Any wallet', kind: 'settle', title: 'Settle after the hold', body: 'Leave the post up for the whole hold, then settle.', done: (c) => c.b?.status === 'paid' },
      { who: 'Creator wallet', kind: 'claim', title: 'Withdraw the reward', body: 'The balance moves only when you claim it.', done: claimed },
    ],
  },
  {
    id: 'missing-term', name: 'Post is missing a required term',
    blurb: 'A post that skips one of the locked terms must be rejected without changing the bond.',
    expect: 'verify_post returns INVALID and names the missing term. The bond stays "open" and the creator can try again before the deadline.',
    terms: ['#ad', '@plainsight-test'], omitTerm: true,
    steps: [
      { who: 'Sponsor wallet', kind: 'create', title: 'Create the bond', body: 'Two required terms are locked.', done: created },
      { who: 'Creator wallet', kind: 'verify', title: 'Verify a post that leaves one term out', body: 'The text below omits the last term on purpose.', done: (c) => c.b?.last_check?.verdict === 'INVALID' },
    ],
  },
  {
    id: 'copied-memo', name: 'Copied memo from another wallet',
    blurb: 'A memo is bound to the wallet that will be paid. Using somebody else\'s memo must fail.',
    expect: 'verify_post returns INVALID: the post does not carry the memo for this bond and wallet. The bond stays "open".',
    terms: ['#ad'], borrowedMemo: true,
    steps: [
      { who: 'Sponsor wallet', kind: 'create', title: 'Create the bond', body: 'One required term is locked.', done: created },
      { who: 'Creator wallet', kind: 'verify', title: 'Verify a post that carries the sponsor\'s memo', body: 'The text below uses the memo made for the sponsor wallet instead of yours.', done: (c) => c.b?.last_check?.verdict === 'INVALID' },
    ],
  },
  {
    id: 'removed', name: 'Post deleted during the hold',
    blurb: 'The creator verifies, then takes the post down before the hold ends. The sponsor must be refunded.',
    expect: 'verify_post returns VALID; after the hold, settle_hold returns REMOVED. Bond ends "refunded_removed" and the sponsor is credited the reward.',
    terms: ['#ad'],
    steps: [
      { who: 'Sponsor wallet', kind: 'create', title: 'Create the bond', body: 'Use the shortest hold (5 minutes).', done: created },
      { who: 'Creator wallet', kind: 'verify', title: 'Publish and verify', body: 'Post the text below and verify it.', done: (c) => !!c.b && c.b.status !== 'open' },
      { who: 'On Bluesky', kind: 'offchain', title: 'Delete the post', body: 'Delete the post on Bluesky before the hold ends. This step happens off-chain, so it has no done mark.', done: () => false },
      { who: 'Any wallet', kind: 'settle', title: 'Settle after the hold', body: 'Both sources should now show nothing.', done: (c) => c.b?.status === 'refunded_removed' },
      { who: 'Sponsor wallet', kind: 'claim', title: 'Withdraw the refund', body: 'The refund is credited to the sponsor.', done: claimed },
    ],
  },
  {
    id: 'expired', name: 'No post, sponsor reclaims',
    blurb: 'Nobody posts. After the verification window closes the sponsor gets the reward back.',
    expect: 'No validators are involved. After the deadline plus 30 minutes, reclaim credits the sponsor and the bond ends "expired".',
    terms: ['#ad'], fastDeadline: true,
    steps: [
      { who: 'Sponsor wallet', kind: 'create', title: 'Create a bond with the shortest deadline', body: 'The deadline is about 11 minutes away.', done: created },
      { who: 'Sponsor wallet', kind: 'reclaim', title: 'Reclaim after the window closes', body: 'Wait for the deadline plus 30 minutes, do not post anything, then reclaim.', done: (c) => c.b?.status === 'expired' },
      { who: 'Sponsor wallet', kind: 'claim', title: 'Withdraw the refund', body: 'Move the credited balance to your wallet.', done: claimed },
    ],
  },
];

type Run = { id: string; scenario: string; did: string; bondId: number | null };
const key = (id: string) => `plainsight.run.${id}`;
const newId = () => Math.random().toString(36).slice(2, 8);

export default function Guide() {
  const [sp, setSp] = useSearchParams();
  const { account, connect } = useWallet();
  const { entries, log, clear, text } = useTxLog();
  const [run, setRun] = useState<Run | null>(null);
  const [bond, setBond] = useState<Bond | null>(null);
  const [pending, setPending] = useState<bigint | null>(null);
  const [memo, setMemo] = useState('');
  const [rkeyInput, setRkeyInput] = useState('');
  const [reward, setReward] = useState('0.01');
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');

  const sc = useMemo(() => SCENARIOS.find((s) => s.id === run?.scenario) ?? SCENARIOS[0], [run?.scenario]);

  useEffect(() => {
    const id = sp.get('run');
    if (!id) return;
    try { const raw = localStorage.getItem(key(id)); if (raw) setRun(JSON.parse(raw)); } catch { /* storage blocked */ }
  }, [sp]);

  const save = (r: Run) => { setRun(r); try { localStorage.setItem(key(r.id), JSON.stringify(r)); } catch { /* storage blocked */ } };
  const start = (scenario: string, did: string) => { const r = { id: newId(), scenario, did, bondId: null }; save(r); setSp({ run: r.id }); setBond(null); setMsg(''); };

  const refresh = useCallback(async () => {
    if (!isDeployed()) return;
    try {
      if (run?.bondId) setBond(await reads.getBond(run.bondId));
      if (account) setPending(await reads.pending(account));
    } catch (e) { setMsg(friendly(e)); }
  }, [run?.bondId, account]);
  useEffect(() => { refresh(); }, [refresh]);

  useEffect(() => {
    if (!bond || !account) return;
    const sponsor = bond.sponsor;
    reads.memoFor(bond.bond_id, sc.borrowedMemo ? sponsor : account).then(setMemo).catch(() => setMemo(''));
  }, [bond?.bond_id, account, sc.borrowedMemo]); // eslint-disable-line react-hooks/exhaustive-deps

  const ctx: Ctx = { b: bond, pending };
  const current = run ? sc.steps.findIndex((s) => s.kind !== 'offchain' && !s.done(ctx)) : -1;

  async function act(label: string, fn: (a: string) => Promise<{ ok: boolean; status: string; execution: string }>) {
    if (!account) { await connect(); return; }
    setBusy(label); setMsg('');
    try {
      const o = await fn(account);
      if (!o.ok) setMsg(`The transaction was ${o.status} with result ${o.execution}.`);
      await refresh();
    } catch (e) { setMsg(friendly(e)); } finally { setBusy(''); }
  }

  async function createStep() {
    if (!run) return;
    await act('create', async (a) => {
      const out = await writes.createBond(a, {
        did: run.did, terms: sc.terms, rewardGen: reward, deadline: nowSec() + (sc.fastDeadline ? 660 : 3600), hold: 300,
      }, log);
      if (out.ok) {
        const ids = await reads.bondsOfSponsor(a);
        if (ids.length) save({ ...run, bondId: ids[ids.length - 1] });
      }
      return out;
    });
  }

  const terms = sc.omitTerm ? sc.terms.slice(0, -1) : sc.terms;
  const pieces = memo ? postPieces(terms, memo) : [];

  return (
    <main className="page">
      <h1>Test guide</h1>
      <p className="lede">Walk one scenario end to end with your own wallets and a Bluesky account. A step turns done only when the contract's stored state shows its result.</p>
      {!isDeployed() && <p className="banner">Set the contract address first; the guide reads real state.</p>}

      <div className="panel">
        <div className="two">
          <label>Scenario
            <select value={run?.scenario ?? SCENARIOS[0].id} onChange={(e) => { if (run) save({ ...run, scenario: e.target.value, bondId: null }); else start(e.target.value, ''); setBond(null); }}>
              {SCENARIOS.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label>Creator's Bluesky identifier (did:plc)
            <input value={run?.did ?? ''} placeholder="did:plc:…" spellCheck={false} onChange={(e) => (run ? save({ ...run, did: e.target.value.trim() }) : start(SCENARIOS[0].id, e.target.value.trim()))} />
          </label>
        </div>
        <p>{sc.blurb}</p>
        <p><strong>Expected:</strong> {sc.expect}</p>
        <p className="muted">Required terms for this run: {sc.terms.join(', ')}. Use two wallets: one as sponsor, one as creator. Switch accounts in your wallet between steps.</p>
        <div className="row">
          {run && <span className="mono">Run {run.id}{run.bondId ? ` · bond #${run.bondId}` : ''}</span>}
          <button className="btn small ghost" onClick={refresh}>Refresh</button>
          <button className="btn small ghost" onClick={() => start(sc.id, run?.did ?? '')}>New run</button>
          <button className="btn small ghost" onClick={() => { if (run) { try { localStorage.removeItem(key(run.id)); } catch { /* */ } } setRun(null); setBond(null); setSp({}); }}>Clear</button>
          {run && <CopyButton text={`${location.origin}/guide?run=${run.id}`} label="Copy resume link" />}
        </div>
      </div>

      {run && (
        <ol className="steps">
          {sc.steps.map((s, i) => {
            const done = s.kind !== 'offchain' && s.done(ctx);
            const isCur = i === current;
            return (
              <li key={i} className={done ? 'done' : isCur ? 'cur' : ''}>
                <div className="sh">
                  <span className="num">{done ? '✓' : i + 1}</span>
                  <strong>{s.title}</strong>
                  <span className="who">{s.who}</span>
                  {s.kind === 'offchain' && <span className="who off">off-chain</span>}
                </div>
                <p>{s.body}</p>

                {isCur && s.kind === 'create' && (
                  <div className="inline">
                    <label>Reward (GEN)<input value={reward} onChange={(e) => setReward(e.target.value)} inputMode="decimal" /></label>
                    <button className="btn" disabled={!!busy || !validDid(run.did) || !isDeployed()} onClick={createStep}>
                      {busy === 'create' ? 'Waiting for consensus…' : account ? 'Create bond' : 'Connect wallet'}
                    </button>
                    {!validDid(run.did) && <small className="error">Enter a valid did:plc above first.</small>}
                  </div>
                )}

                {isCur && s.kind === 'verify' && bond && (
                  <div>
                    {memo ? (<><PostSample pieces={pieces} /><CopyButton text={plain(pieces)} label="Copy post text" /></>) : <p className="muted">Connect the creator wallet to see its memo.</p>}
                    <div className="inline">
                      <input value={rkeyInput} onChange={(e) => setRkeyInput(e.target.value)} placeholder="Post link or record key" spellCheck={false} />
                      <button className="btn" disabled={!!busy || !validRkey(parseRkey(rkeyInput))} onClick={() => act('verify', (a) => writes.verifyPost(a, bond.bond_id, parseRkey(rkeyInput), log))}>
                        {busy === 'verify' ? 'Waiting for consensus…' : 'Verify post'}
                      </button>
                    </div>
                    {bond.last_check && <p className="note">Last check: <strong>{bond.last_check.verdict}</strong>. {bond.last_check.why}</p>}
                  </div>
                )}

                {isCur && s.kind === 'settle' && bond && (
                  <div className="inline">
                    <button className="btn" disabled={!!busy || nowSec() < bond.hold_ends} onClick={() => act('settle', (a) => writes.settleHold(a, bond.bond_id, log))}>
                      {busy === 'settle' ? 'Waiting for consensus…' : 'Settle hold'}
                    </button>
                    {nowSec() < bond.hold_ends && <small>Hold ends in {span(bond.hold_ends - nowSec())} ({when(bond.hold_ends)}).</small>}
                  </div>
                )}

                {isCur && s.kind === 'reclaim' && bond && (
                  <div className="inline">
                    <button className="btn" disabled={!!busy || nowSec() <= bond.verify_until} onClick={() => act('reclaim', (a) => writes.reclaim(a, bond.bond_id, log))}>
                      {busy === 'reclaim' ? 'Sending…' : 'Reclaim'}
                    </button>
                    {nowSec() <= bond.verify_until && <small>Opens in {span(bond.verify_until - nowSec())} ({when(bond.verify_until)}).</small>}
                  </div>
                )}

                {isCur && s.kind === 'claim' && (
                  <div className="inline">
                    <button className="btn" disabled={!!busy || !pending || pending === 0n} onClick={() => act('claim', (a) => writes.claim(a, log))}>
                      {busy === 'claim' ? 'Sending…' : 'Claim'}
                    </button>
                    <small>Connected wallet balance: {pending === null ? '…' : pending.toString()} wei. Use the wallet that was credited.</small>
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
      {msg && <p className="error">{msg}</p>}
      {bond && <p><Link to={`/bond/${bond.bond_id}`}>Open bond #{bond.bond_id}</Link> · state: <strong>{bond.status}</strong></p>}

      <section>
        <div className="sect-head">
          <h2>Transaction log</h2>
          <CopyButton text={text()} label="Copy log" />
          <button className="btn small ghost" onClick={clear}>Clear log</button>
        </div>
        {entries.length === 0 ? <p className="muted">Transactions sent from this tab appear here with their status and execution result.</p> : (
          <div className="logwrap"><table className="log"><thead><tr><th>Action</th><th>Status</th><th>Execution</th><th>Tx</th></tr></thead><tbody>
            {entries.map((e, i) => (
              <tr key={i}><td>{e.action}</td><td>{e.status}</td><td>{e.execution}</td>
                <td>{e.hash === '-' ? <span title={e.note}>{e.note?.slice(0, 40)}</span> : <a className="mono" href={txUrl(e.hash)} target="_blank" rel="noreferrer">{e.hash.slice(0, 10)}…</a>}</td></tr>
            ))}
          </tbody></table></div>
        )}
      </section>
    </main>
  );
}
