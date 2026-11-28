import { Link } from 'react-router-dom';

export default function Docs() {
  return (
    <main className="page docs">
      <nav className="toc" aria-label="On this page">
        <a href="#overview">Overview</a><a href="#how">How it works</a><a href="#architecture">Architecture</a>
        <a href="#contract">Smart contract</a><a href="#api">API reference</a><a href="#faq">FAQ</a>
      </nav>
      <article>
        <h1>Docs</h1>

        <h2 id="overview">Overview</h2>
        <p>Plainsight is an escrow for disclosed posts. A sponsor locks a reward against one Bluesky account and up to five required terms. The creator publishes a post that carries those terms and a memo token, and asks GenLayer validators to verify it. After a hold period the validators read the post again; only if it is still there, unchanged, is the creator paid. If it is gone, the sponsor is refunded.</p>
        <p>Neither party chooses the evidence. The sponsor cannot claim a deletion that did not happen, and the creator cannot point validators at a page of their own.</p>

        <h2 id="how">How it works</h2>
        <ol>
          <li><strong>Create.</strong> The sponsor sends the reward with the creator's <code>did:plc</code>, the terms, a post deadline and a hold period. These are locked at creation.</li>
          <li><strong>Post.</strong> The creator reads their memo (bound to the bond and their wallet) and publishes a top-level post containing every term and the memo.</li>
          <li><strong>Verify.</strong> <code>verify_post</code> takes the post's record key. Every validator reads the post from the Bluesky indexer and from the account's own data server and must reach the same facts. The indexer's clock decides whether it was on time.</li>
          <li><strong>Hold.</strong> After the hold, <code>settle_hold</code> reads both sources again: <em>HELD</em> pays the creator, <em>REMOVED</em> or <em>ALTERED</em> refunds the sponsor.</li>
          <li><strong>Claim.</strong> Settling only credits a balance. <code>claim</code> moves it.</li>
        </ol>
        <p>Every locked reward has an exit: the sponsor can reclaim if nothing was verified in time, and anyone can close a stuck hold with an even split.</p>

        <h2 id="architecture">Architecture</h2>
        <table><thead><tr><th>Part</th><th>Owns</th></tr></thead><tbody>
          <tr><td>Frontend</td><td>Forms, wallet connection, reading state, the test guide.</td></tr>
          <tr><td>Contract</td><td>Bond terms, memo derivation, the verdict rule, the money.</td></tr>
          <tr><td>External sources</td><td>The post itself, as served by two Bluesky systems.</td></tr>
        </tbody></table>
        <table><thead><tr><th>Host</th><th>URL pattern</th><th>Fetch</th><th>Deciding field</th></tr></thead><tbody>
          <tr><td>public.api.bsky.app</td><td>/xrpc/app.bsky.feed.getPosts?uris=at://&lt;did&gt;/app.bsky.feed.post/&lt;rkey&gt;</td><td>web.get</td><td>author, cid, text, no reply, indexedAt</td></tr>
          <tr><td>plc.directory</td><td>/&lt;did&gt;</td><td>web.get</td><td>the account's data-server address (must be Bluesky-run)</td></tr>
          <tr><td>the data server</td><td>/xrpc/com.atproto.repo.getRecord?repo=&lt;did&gt;&amp;collection=app.bsky.feed.post&amp;rkey=&lt;rkey&gt;</td><td>web.get</td><td>author, cid, text, no reply</td></tr>
        </tbody></table>
        <p>The two sources are two Bluesky systems, the indexer and the repository host, not two companies. Accounts hosted elsewhere are reported UNSUPPORTED.</p>

        <h2 id="contract">Smart contract</h2>
        <table><thead><tr><th>Verdict</th><th>When</th><th>Effect</th></tr></thead><tbody>
          <tr><td>VALID</td><td>both sources show a compliant post indexed on time</td><td>bond becomes posted</td></tr>
          <tr><td>INVALID</td><td>both show a post that breaks a rule</td><td>nothing changes; reason recorded</td></tr>
          <tr><td>MISSING / SPLIT / UNREADABLE / UNSUPPORTED</td><td>no post, sources disagree, unreadable, or unsupported host</td><td>nothing changes; ask again</td></tr>
          <tr><td>HELD</td><td>same record, unchanged, after the hold</td><td>creator credited</td></tr>
          <tr><td>REMOVED / ALTERED</td><td>post gone or changed during the hold</td><td>sponsor credited</td></tr>
        </tbody></table>
        <p>Validators compare verdict, reason, record id, indexed time and an evidence digest exactly. Nothing is a score, so there is no tolerance band.</p>

        <h2 id="api">API reference</h2>
        <table><thead><tr><th>Method</th><th>Kind</th><th>Purpose</th></tr></thead><tbody>
          <tr><td>create_bond(creator_did, terms, deadline, hold_seconds)</td><td>write, payable</td><td>Lock a reward and the terms</td></tr>
          <tr><td>verify_post(bond_id, rkey)</td><td>write, consensus</td><td>Verify the creator's post</td></tr>
          <tr><td>settle_hold(bond_id)</td><td>write, consensus</td><td>Re-read the post after the hold</td></tr>
          <tr><td>reclaim(bond_id)</td><td>write</td><td>Sponsor exit when nothing was verified</td></tr>
          <tr><td>force_close(bond_id)</td><td>write</td><td>Even split when a hold cannot settle</td></tr>
          <tr><td>claim()</td><td>write</td><td>Withdraw the credited balance</td></tr>
          <tr><td>get_bond, list_bonds, bonds_of_sponsor, bonds_for_did, memo_for, get_pending_balance, policy</td><td>view</td><td>Read state</td></tr>
        </tbody></table>

        <h2 id="faq">FAQ</h2>
        <h3>Does a model judge the post?</h3>
        <p>No. Every rule is code over JSON from the sources.</p>
        <h3>Can a creator backdate a post?</h3>
        <p>The creator's own timestamp is never used. The indexer's time decides.</p>
        <h3>Can somebody else claim the creator's post?</h3>
        <p>The memo is derived from the bond and the wallet that will be paid, so a copied post fails for any other wallet, and a post can fill only one bond.</p>
        <h3>When is money paid out?</h3>
        <p>Settling credits a balance; <Link to="/claim">claiming</Link> sends it. On GenLayer, transfers out of a contract wait for finalization, so a claim is provisional until then.</p>
        <h3>What do the tests prove?</h3>
        <p>The repository tests execute the real contract under the GenVM SDK in direct mode with mocked web responses. They prove the rules, validator agreement, money paths and guards. They do not prove live network behavior, real validators or multi-node timing.</p>
      </article>
    </main>
  );
}
