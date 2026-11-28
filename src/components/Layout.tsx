import { NavLink, Outlet, Link } from 'react-router-dom';
import { useWallet } from '../context/Wallet';
import { short } from '../lib/format';
import { DeployBanner } from './DeployBanner';

export function Layout() {
  const { account, connect, error } = useWallet();
  return (
    <>
      <header className="top">
        <Link to="/" className="brand" aria-label="Plainsight home">
          <img src="/favicon.svg" alt="" width="28" height="28" />
          <span>Plainsight</span>
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>Bonds</NavLink>
          <NavLink to="/new">New bond</NavLink>
          <NavLink to="/claim">Claim</NavLink>
          <NavLink to="/guide">Test guide</NavLink>
          <NavLink to="/docs">Docs</NavLink>
        </nav>
        <button type="button" className="btn small" onClick={connect}>
          {account ? short(account, 4) : 'Connect wallet'}
        </button>
      </header>
      <DeployBanner />
      {error && <div className="banner bad" role="alert">{error}</div>}
      <Outlet />
      <footer className="foot">
        <span>Plainsight runs on GenLayer StudioNet, a temporary test network. The repository tests are the proof of behavior, not a deployed address.</span>
      </footer>
    </>
  );
}
