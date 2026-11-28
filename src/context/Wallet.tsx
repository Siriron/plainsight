import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { ensureChain } from '../lib/chain';

type WalletState = { account: string | null; connect: () => Promise<void>; hasWallet: boolean; error: string | null };
const Ctx = createContext<WalletState>({ account: null, connect: async () => {}, hasWallet: false, error: null });

export function WalletProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const eth = window.ethereum;
    if (!eth) return;
    eth.request({ method: 'eth_accounts' }).then((a: string[]) => { if (a[0]) setAccount(a[0]); }).catch(() => {});
    const onChange = (a: string[]) => setAccount(a[0] || null);
    if (eth.on) eth.on('accountsChanged', onChange);
    return () => { if (eth.removeListener) eth.removeListener('accountsChanged', onChange); };
  }, []);

  const connect = useCallback(async () => {
    setError(null);
    const eth = window.ethereum;
    if (!eth) { setError('No browser wallet found. Install MetaMask or open this page in a wallet browser.'); return; }
    try {
      await ensureChain();
      const a: string[] = await eth.request({ method: 'eth_requestAccounts' });
      setAccount(a[0] || null);
    } catch (e: any) {
      setError(e?.message ?? 'Could not connect the wallet.');
    }
  }, []);

  return <Ctx.Provider value={{ account, connect, hasWallet: !!window.ethereum, error }}>{children}</Ctx.Provider>;
}

export const useWallet = () => useContext(Ctx);
