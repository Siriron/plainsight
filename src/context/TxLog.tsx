import { createContext, useCallback, useContext, useState, type ReactNode } from 'react';
import type { Outcome } from '../lib/chain';

export type LogEntry = { at: string; action: string; status: string; execution: string; hash: string; note?: string };
type LogState = { entries: LogEntry[]; log: (action: string, o: Outcome | { error: string }) => void; clear: () => void; text: () => string };
const Ctx = createContext<LogState>({ entries: [], log: () => {}, clear: () => {}, text: () => '' });

export function TxLogProvider({ children }: { children: ReactNode }) {
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const log = useCallback((action: string, o: Outcome | { error: string }) => {
    const at = new Date().toISOString();
    const e: LogEntry = 'error' in o
      ? { at, action, status: 'FAILED', execution: '-', hash: '-', note: o.error }
      : { at, action, status: o.status + (o.provisional ? ' (provisional)' : ''), execution: o.execution, hash: o.hash };
    setEntries((prev) => [e, ...prev].slice(0, 100));
  }, []);
  const clear = useCallback(() => setEntries([]), []);
  const text = useCallback(
    () => entries.map((e) => `${e.at}  ${e.action}  status=${e.status}  execution=${e.execution}  tx=${e.hash}${e.note ? '  note=' + e.note : ''}`).join('\n'),
    [entries],
  );
  return <Ctx.Provider value={{ entries, log, clear, text }}>{children}</Ctx.Provider>;
}

export const useTxLog = () => useContext(Ctx);
