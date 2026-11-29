// The single place the deployed contract address lives (StudioNet).
export const CONTRACT_ADDRESS = '0x2910410144bec720e0323de8C86A476E7c617aAE' as string;

export const STUDIONET = {
  chainId: '0xF22F', // 61999
  chainName: 'GenLayer StudioNet',
  rpcUrls: ['https://studio.genlayer.com/api'],
  nativeCurrency: { name: 'GEN', symbol: 'GEN', decimals: 18 },
  blockExplorerUrls: ['https://explorer-studio.genlayer.com'],
};

export const EXPLORER = 'https://explorer-studio.genlayer.com';
export const txUrl = (hash: string) => `${EXPLORER}/transactions/${hash}`;
export const addressUrl = (addr: string) => `${EXPLORER}/address/${addr}`;
export const isDeployed = () => /^0x[0-9a-fA-F]{40}$/.test(CONTRACT_ADDRESS);
