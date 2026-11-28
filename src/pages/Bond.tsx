import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { addressUrl, isDeployed } from '../config/chains';
import { reads, writes, type Bond } from '../lib/api';
import { friendly } from '../lib/chain';
import { gen, nowSec, parseRkey, short, span, validRkey, when } from '../lib/format';
import { useTxLog } from '../context/TxLog';
import { useWallet } from '../context/Wallet';
import { CopyButton } from '../components/Copy';
import { PostSample, type Piece } from '../components/PostSample';
import { StateLine, STATUS_LABEL } from '../components/StateLine';

export function postPieces(terms: string[], memo: string): Piece[] {
  const out: Piece[] = [{ t: 'Sharing this with you. ' }];
  terms.forEach((t) => { out.push({ t, mark: 'term' }); out.push({ t: ' ' }); });
  out.push({ t: memo, mark: 'memo' });
  return out;
}
export const plain = (p: Piece[]) => p.map((x) => x.t).join('');

export default function BondPage() {
  const { id } = useParams();
  const bondId = Number(id);
  const { account, connect } = useWallet();
  const { log } = useTxLog();
  const [bond, setBond] = useState<Bond | null>(null);
  const [memo, setMemo] = useState('');
  const [rkeyInput, setRkeyInput] = useState('');
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    if (!isDeployed() || !Number.isInteger(bondId) || bondId < 1) return;
    setErr('');
    try { setBond(await reads.getBond(bondId)); } catch (e) { setErr(/not found/i.test(String(e)) ? 'No bond with that number.' : friendly(e)); }
  }, [bondId]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (account && bond && isDeployed()) reads.memoFor(bond.bond_id, account).then(setMemo).catch(() => setMemo(''));
  }, [account, bond?.bond_id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run(label: string, fn: (acct: string) => Promise<{ ok: boolean; status: string; execution: string }>) {
    if (!account) { await connect(); return; }
    setBusy(label); setMsg('');
    try {
      const out = await fn(account);
      if (!out.ok) setMsg(`The transaction was ${out.status} with result ${out.execution}. Nothing changed.`);
      await load();
    } catch (e) { setMsg(friendly(e)); } finally { setBusy(''); }
  }

  if (!Number.isInteger(bondId) || bondId < 1) return <main className="page narrow"><h1>Bond not found</h1><Link to="/">Back to bonds</Link></main>;
  if (err) return <main className="page narrow"><h1>{err}</h1><Link to="/">Back to bonds</Link></main>;
  if (!bond) return <main className="page narrow"><p className="muted">{isDeployed() ? 'Loading bond…' : 'Set the contract address to read bonds.'}</p></main>;

  const t = nowSec();
  const me = account?.toLowerCase() ?? '';
  const isSponsor = me === bond.sponsor;
  const rkey = parseRkey(rkeyInput);
  const pieces = memo ? postPieces(bond.terms, memo) : [];
  const canVerify = bond.status === 'open' && t <= bond.verify_until;
  const canSettle = bond.status === 'posted' && t >= bond.hold_ends;
  const canReclaim = bond.status === 'open' && t > bond.verify_until;
  const canForce = bond.status === 'posted' && t >= bond.force_close_after;
  const lc = bond.last_check;

  return (
    <main className="page">
      <p className="crumb"><Link to="/">Bonds</Link> / #{bond.bond_id}</p>
      <div className="sect-head">
        <h1>Bond #{bond.bond_id}</h1>
        <span className={`pill ${bond.status}`}>{STATUS_LABEL[bond.status]}</span>
        <span className="amt big">{gen(bond.reward)} GEN</span>
        <button className="btn small ghost" onClick={load}>Refresh</button>
      </div>
      <StateLine bond={bond} />

      <div className="cols">
        <section>
          <h2>Locked terms</h2>
          <dl className="facts">
            <dt>Creator account</dt><dd className="mono">{bond.creator_did}</dd>
            <dt>Sponsor</dt><dd className="mono"><a href={addressUrl(bond.sponsor)} target="_blank" rel="noreferrer">{short(bond.sponsor, 6)}</a>{isSponsor && ' (you)'}</dd>
            <dt>Required terms</dt><dd>{bond.terms.map((x) => <mark key={x} className="term">{x}</mark>)}</dd>
            <dt>Post deadline</dt><dd>{when(bond.deadline)} <span className="muted">({bond.deadline > t ? `in ${span(bond.deadline - t)}` : `${span(t - bond.deadline)} ago`})</span></dd>
            <dt>Verification open until</dt><dd>{when(bond.verify_until)}</dd>
            <dt>Hold after posting</dt><dd>{span(bond.hold_seconds)}</dd>
            {bond.status !== 'open' && bond.posted_at > 0 && (<>
              <dt>Post indexed</dt><dd>{when(bond.posted_at)}</dd>
              <dt>Hold ends</dt><dd>{when(bond.hold_ends)} <span className="muted">({bond.hold_ends > t ? `in ${span(bond.hold_ends - t)}` : 'elapsed'})</span></dd>
              <dt>Verified post</dt><dd className="mono">{bond.post_rkey}</dd>
              <dt>Paid wallet</dt><dd className="mono">{short(bond.creator_wallet, 6)}</dd>
            </>)}
          </dl>
          {bond.note && <p className="note">{bond.note}</p>}
          {lc && (
            <div className={`verdict ${lc.verdict === 'VALID' ? 'ok' : 'warn'}`}>
              <strong>Last check: {lc.verdict}</strong>
              <p>{lc.why}</p>
              <small className="mono">evidence {short(lc.evidence, 8)} · post {lc.rkey} · by {short(lc.by, 4)}</small>
            </div>
          )}
        </section>

        <section>
          <h2>Actions</h2>
          {!account && <p><button className="btn" onClick={connect}>Connect wallet</button></p>}

          {account && bond.status === 'open' && !isSponsor && (
            <div className="panel">
              <h3>1. Publish the post</h3>
              <p>Post this on the Bluesky account <span className="mono">{short(bond.creator_did, 8)}</span> as a top-level post. The memo is bound to this bond and to your wallet; a post carrying anyone else's memo will not match.</p>
              {memo ? (<>
                <PostSample pieces={pieces} />
                <CopyButton text={plain(pieces)} label="Copy post text" />
              </>) : <p className="muted">Reading your memo…</p>}
              <h3>2. Verify it</h3>
              <label>Post link or record key
                <input value={rkeyInput} onChange={(e) => setRkeyInput(e.target.value)} placeholder="https://bsky.app/profile/…/post/3kkz2bsvbpk2e" spellCheck={false} />
              </label>
              {rkeyInput && !validRkey(rkey) && <p className="error">That does not look like a post record key (13 letters and digits).</p>}
              <button className="btn" disabled={!canVerify || !validRkey(rkey) || !!busy} onClick={() => run('verify', (a) => writes.verifyPost(a, bond.bond_id, rkey, log))}>
                {busy === 'verify' ? 'Waiting for consensus… this can take several minutes' : 'Verify post'}
              </button>
              {!canVerify && <p className="muted">The verification window has closed.</p>}
            </div>
          )}

          {account && bond.status === 'open' && isSponsor && (
            <div className="panel">
              <p>The creator has until {when(bond.verify_until)} to verify a post. {canReclaim ? 'The window has closed.' : 'You can reclaim the reward after that if nothing was verified.'}</p>
              <button className="btn" disabled={!canReclaim || !!busy} onClick={() => run('reclaim', (a) => writes.reclaim(a, bond.bond_id, log))}>
                {busy === 'reclaim' ? 'Sending…' : 'Reclaim reward'}
              </button>
            </div>
          )}

          {bond.status === 'posted' && (
            <div className="panel">
              <p>{canSettle ? 'The hold has ended. Anyone can ask the validators to read the post again.' : `The hold ends in ${span(bond.hold_ends - t)}. Settling opens then.`}</p>
              <button className="btn" disabled={!canSettle || !!busy} onClick={() => run('settle', (a) => writes.settleHold(a, bond.bond_id, log))}>
                {busy === 'settle' ? 'Waiting for consensus… this can take several minutes' : 'Settle hold'}
              </button>
              <p className="muted">If the sources are unclear (split or unreadable) nothing changes and you can ask again.</p>
              <hr />
              <p>If settling keeps failing, the bond can be closed with an even split {canForce ? 'now' : `after ${when(bond.force_close_after)}`}.</p>
              <button className="btn ghost" disabled={!canForce || !!busy} onClick={() => run('force', (a) => writes.forceClose(a, bond.bond_id, log))}>
                {busy === 'force' ? 'Sending…' : 'Close and split evenly'}
              </button>
            </div>
          )}

          {['paid', 'refunded_removed', 'expired', 'closed_split'].includes(bond.status) && (
            <div className="panel"><p>This bond is settled. Credited funds are withdrawn from the <Link to="/claim">Claim</Link> page; the payout lands once the transaction finalizes.</p></div>
          )}
          {msg && <p className="error">{msg}</p>}
        </section>
      </div>
    </main>
  );
}
