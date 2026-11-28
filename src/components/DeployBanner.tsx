import { isDeployed } from '../config/chains';

export function DeployBanner() {
  if (isDeployed()) return null;
  return (
    <div className="banner" role="status">
      This build has no contract address yet. Deploy <code>contracts/plainsight.py</code> to StudioNet and paste the address into{' '}
      <code>src/config/chains.ts</code>. Until then the pages render but nothing can be read or sent.
    </div>
  );
}
