import { useCallback, useEffect, useState } from 'react';
import { isDeployed } from '../config/chains';
import { reads, writes } from '../lib/api';
import { friendly } from '../lib/chain';
import { gen } from '../lib/format';
import { useTxLog } from '../context/TxLog';
import { useWallet } from '../context/Wallet';

export default function Claim() {
  const { account, connect } = useWallet();
  const { log } = useTxLog();
  const [pending, setPending] = useState<bigint | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    if (!account || !isDeployed()) return;
    try { setPending(await reads.pending(account)); } catch (e) { setMsg(friendly(e)); }
  }, [account]);
  useEffect(() => { load(); }, [load]);

  async function claim() {
    if (!account) return;
    setBusy(true); setMsg('');
    try {
      const out = await writes.claim(account, log);
      setMsg(out.ok ? 'Claim sent. The transfer arrives when the transaction finalizes; until then it is provisional and can still be appealed.' : `The transaction was ${out.status} with result ${out.execution}.`);
      await load();
    } catch (e) { setMsg(friendly(e)); } finally { setBusy(false); }
  }

  return (
    <main className="page narrow">
      <h1>Claim</h1>
      <p className="lede">Settling a bond only credits a balance. Moving the money is a separate step you take yourself.</p>
      {!account ? <button className="btn" onClick={connect}>Connect wallet</button> : (
        <div className="panel">
          <p className="bigfig">{pending === null ? '…' : gen(pending)} <span>GEN waiting for you</span></p>
          <button className="btn" disabled={busy || !pending || pending === 0n || !isDeployed()} onClick={claim}>{busy ? 'Sending…' : 'Withdraw'}</button>
          <button className="btn ghost" onClick={load}>Refresh</button>
        </div>
      )}
      {msg && <p className="note">{msg}</p>}
    </main>
  );
}
