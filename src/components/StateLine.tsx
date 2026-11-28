import type { Bond } from '../lib/api';
import { nowSec } from '../lib/format';

const STEPS = ['Funded', 'Post verified', 'Held', 'Settled'];

export const STATUS_LABEL: Record<Bond['status'], string> = {
  open: 'Waiting for the post',
  posted: 'Post verified, holding',
  paid: 'Paid to the creator',
  refunded_removed: 'Refunded: post removed',
  expired: 'Refunded: no post',
  closed_split: 'Closed: split evenly',
};

function stage(b: Bond): { at: number; tone: 'ok' | 'back' | 'now' } {
  const t = nowSec();
  switch (b.status) {
    case 'open': return { at: 0, tone: 'now' };
    case 'posted': return { at: t >= b.hold_ends ? 2 : 1, tone: 'now' };
    case 'paid': return { at: 3, tone: 'ok' };
    default: return { at: 3, tone: 'back' };
  }
}

export function StateLine({ bond }: { bond: Bond }) {
  const s = stage(bond);
  return (
    <ol className={`stateline ${s.tone}`} aria-label={`Progress: ${STATUS_LABEL[bond.status]}`}>
      {STEPS.map((label, i) => (
        <li key={label} className={i < s.at ? 'done' : i === s.at ? 'here' : ''}>
          <span className="dot" />
          <span className="lab">{label}</span>
        </li>
      ))}
    </ol>
  );
}
