import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <main className="page narrow">
      <h1>No such page</h1>
      <p className="lede">That address does not lead anywhere in Plainsight.</p>
      <Link className="btn" to="/">Back to bonds</Link>
    </main>
  );
}
