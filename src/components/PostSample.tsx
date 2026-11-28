export type Piece = { t: string; mark?: 'term' | 'memo' };

export function PostSample({ pieces, handle = 'creator.bsky.social' }: { pieces: Piece[]; handle?: string }) {
  return (
    <figure className="post">
      <figcaption>
        <span className="avatar" aria-hidden="true" />
        <span className="handle">{handle}</span>
        <span className="when">top-level post</span>
      </figcaption>
      <p>
        {pieces.map((p, i) =>
          p.mark ? <mark key={i} className={p.mark}>{p.t}</mark> : <span key={i}>{p.t}</span>,
        )}
      </p>
    </figure>
  );
}
