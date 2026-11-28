import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { isDeployed } from '../config/chains';
import { reads, writes, type Policy } from '../lib/api';
import { friendly } from '../lib/chain';
import { nowSec, span, validDid } from '../lib/format';
import { useTxLog } from '../context/TxLog';
import { useWallet } from '../context/Wallet';

const HOLDS = [
  { label: '5 minutes (testing)', v: 300 },
  { label: '1 hour', v: 3600 },
  { label: '24 hours', v: 86400 },
  { label: '7 days', v: 7 * 86400 },
];

function localInput(sec: number): string {
  const d = new Date(sec * 1000);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

export default function Create() {
  const { account, connect } = useWallet();
  const { log } = useTxLog();
  const nav = useNavigate();
  const [did, setDid] = useState('');
  const [terms, setTerms] = useState('#ad');
  const [reward, setReward] = useState('0.01');
  const [deadline, setDeadline] = useState(localInput(nowSec() + 7200));
  const [hold, setHold] = useState(HOLDS[1].v);
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  useEffect(() => { if (isDeployed()) reads.policy().then(setPolicy).catch(() => {}); }, []);

  const termList = terms.split('\n').map((t) => t.trim()).filter(Boolean);
  const dl = Math.floor(new Date(deadline).getTime() / 1000);
  const problems: string[] = [];
  if (!validDid(did.trim())) problems.push('The creator identifier must be a did:plc value (24 characters after did:plc:).');
  if (termList.length < 1 || termList.length > 5) problems.push('Give between 1 and 5 required terms, one per line.');
  if (termList.some((t) => t.length > 40)) problems.push('Each term is at most 40 characters.');
  if (!(Number(reward) > 0)) problems.push('The reward must be more than zero.');
  if (!Number.isFinite(dl) || dl < nowSec() + (policy?.min_deadline_ahead ?? 600) + 60) problems.push(`The deadline must be at least ${span(policy?.min_deadline_ahead ?? 600)} from now.`);

  async function submit() {
    if (!account) { await connect(); return; }
    setBusy(true); setMsg('');
    try {
      const out = await writes.createBond(account, { did: did.trim(), terms: termList, rewardGen: reward, deadline: dl, hold }, log);
      if (!out.ok) { setMsg(`The transaction was ${out.status} with result ${out.execution}. Check the values and try again.`); return; }
      const ids = await reads.bondsOfSponsor(account);
      nav(ids.length ? `/bond/${ids[ids.length - 1]}` : '/');
    } catch (e) { setMsg(friendly(e)); } finally { setBusy(false); }
  }

  return (
    <main className="page narrow">
      <h1>New bond</h1>
      <p className="lede">Everything the validators will check is fixed here, before any post exists. Nobody can reshape it afterwards.</p>
      <div className="form">
        <label>Creator's Bluesky identifier
          <input value={did} onChange={(e) => setDid(e.target.value)} placeholder="did:plc:…" spellCheck={false} />
          <small>Find it by pasting the creator's handle into a Bluesky DID lookup. Only Bluesky-hosted did:plc accounts are supported.</small>
        </label>
        <label>Required terms, one per line
          <textarea rows={4} value={terms} onChange={(e) => setTerms(e.target.value)} />
          <small>Each term must appear in the post as a whole token, in any letter case. Example: <code>#ad</code> and the brand's handle.</small>
        </label>
        <div className="two">
          <label>Reward (GEN)
            <input inputMode="decimal" value={reward} onChange={(e) => setReward(e.target.value)} />
          </label>
          <label>Post deadline
            <input type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </label>
        </div>
        <label>Hold period after the post is indexed
          <select value={hold} onChange={(e) => setHold(Number(e.target.value))}>
            {HOLDS.map((h) => <option key={h.v} value={h.v}>{h.label}</option>)}
          </select>
          <small>The post must still be there, unchanged, when this period ends.</small>
        </label>
        <ul className="terms-summary">
          <li>If no compliant post is verified by the deadline plus {span(policy?.verify_grace ?? 1800)}, you can reclaim the reward.</li>
          <li>If the hold cannot be settled for {span(policy?.settle_window ?? 86400)} after it ends, anyone can close the bond and the reward splits evenly.</li>
        </ul>
        {problems.length > 0 && did + terms !== '' && <ul className="error-list">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        {msg && <p className="error">{msg}</p>}
        <button className="btn" disabled={busy || (!!account && problems.length > 0) || !isDeployed()} onClick={submit}>
          {busy ? 'Waiting for consensus… this can take several minutes' : account ? 'Lock reward and create bond' : 'Connect wallet'}
        </button>
      </div>
    </main>
  );
}
