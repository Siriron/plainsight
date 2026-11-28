import { formatEther } from 'viem';

export const nowSec = () => Math.floor(Date.now() / 1000);

export function gen(wei: number | bigint | string): string {
  const s = formatEther(BigInt(wei));
  return s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
}

export function short(s: string, n = 6): string {
  return s.length <= n * 2 + 2 ? s : `${s.slice(0, n + 2)}…${s.slice(-n)}`;
}

export function when(sec: number): string {
  if (!sec) return '–';
  return new Date(sec * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

export function span(sec: number): string {
  const s = Math.abs(Math.round(sec));
  if (s < 90) return `${s}s`;
  if (s < 5400) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} d`;
}

/** Accepts a bsky.app post URL, an at:// URI, or a bare record key and returns the record key. */
export function parseRkey(input: string): string {
  const t = input.trim().replace(/[?#].*$/, '').replace(/\/+$/, '');
  const last = t.split('/').pop() ?? '';
  return last;
}

export function validRkey(r: string): boolean {
  return /^[2-7a-z]{13}$/.test(r);
}

export function validDid(d: string): boolean {
  return /^did:plc:[a-z2-7]{24}$/.test(d);
}
