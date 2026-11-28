import { Component, type ReactNode } from 'react';

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <main className="page narrow">
        <h1>Something broke on this page</h1>
        <p className="lede">{this.state.error.message}</p>
        <p><a className="btn" href="/">Back to bonds</a></p>
      </main>
    );
  }
}
