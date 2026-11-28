import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { isDeployed } from '../config/chains';
import { reads, type Bond } from '../lib/api';
import { friendly } from '../lib/chain';
import { gen, short, span, nowSec } from '../lib/format';
import { PostSample } from '../components/PostSample';
import { StateLine, STATUS_LABEL } from '../components/StateLine';

const SAMPLE = [
  { t: 'Spent the week with the new trail shoes from ' },
  { t: '@brandco', mark: 'term' as const },
  { t: ', and yes they were sent to me. ' },
  { t: '#ad', mark: 'term' as const },
  { t: ' ' },
  { t: 'ps-9f21c07ab3e45d18', mark: 'memo' as const },
];

export default function Home() {
  const [items, setItems] = useState<Bond[]>([]);
  const [total, setTotal] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const load = useCallback(async (reset: boolean) => {
    if (!isDeployed()) return;
    setBusy(true); setErr('');
    try {
      const page = await reads.listBonds(reset ? 0 : items.length, 20);
      setTotal(page.total);
      setItems((prev) => (reset ? page.items : [...prev, ...page.items]));
    } catch (e) { setErr(friendly(e)); } finally { setBusy(false); }
  }, [items.length]);

  useEffect(() => { load(true); /* first page only */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <main className="page">
      <section className="hero">
        <div>
          <h1>Pay for the post, and only while it is still up.</h1>
          <p className="lede">
            A sponsor locks a reward against one Bluesky account and a few required terms. The creator posts, GenLayer validators read the post from two
            Bluesky systems, and the reward is released only after the post has stayed live for the hold period. No model judges anything; every rule is code over what the
            sources say.
          </p>
          <div className="row">
            <Link className="btn" to="/new">Create a bond</Link>
            <Link className="btn ghost" to="/docs">How it works</Link>
          </div>
        </div>
        <div>
          <PostSample pieces={SAMPLE} />
          <ul className="checks" aria-label="What validators check">
            <li><mark className="term">Terms</mark> the sponsor locked, as whole tokens</li>
            <li><mark className="memo">Memo</mark> bound to this bond and the creator's wallet</li>
            <li>Right account, top-level post, indexed before the deadline</li>
            <li>Both sources show the same record, then again after the hold</li>
          </ul>
        </div>
      </section>

      <section>
        <div className="sect-head">
          <h2>Bonds</h2>
          <button className="btn small ghost" onClick={() => load(true)} disabled={busy || !isDeployed()}>Refresh</button>
        </div>
        {err && <p className="error">{err}</p>}
        {!isDeployed() && <p className="muted">Bonds appear here once the contract address is set.</p>}
        {isDeployed() && !busy && items.length === 0 && !err && <p className="muted">No bonds yet. Be the first sponsor.</p>}
        <ul className="rows">
          {items.map((b) => (
            <li key={b.bond_id}>
              <Link to={`/bond/${b.bond_id}`} className="rowlink">
                <div className="r1">
                  <strong>Bond #{b.bond_id}</strong>
                  <span className={`pill ${b.status}`}>{STATUS_LABEL[b.status]}</span>
                  <span className="amt">{gen(b.reward)} GEN</span>
                </div>
                <div className="r2">
                  <span>{short(b.creator_did, 10)}</span>
                  <span>{b.terms.join('  ')}</span>
                  <span>{b.status === 'open' ? (b.deadline > nowSec() ? `deadline in ${span(b.deadline - nowSec())}` : 'deadline passed') : `hold ${span(b.hold_seconds)}`}</span>
                </div>
                <StateLine bond={b} />
              </Link>
            </li>
          ))}
        </ul>
        {items.length < total && <button className="btn ghost" disabled={busy} onClick={() => load(false)}>Load older bonds</button>}
      </section>
    </main>
  );
}
