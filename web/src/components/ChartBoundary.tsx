import { Component, type ReactNode } from "react";

export class ChartBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? (
      <p className="rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-5 py-4 text-sm text-[var(--ink-muted)]">
        Chart unavailable. See the table below.
      </p>
    ) : (
      this.props.children
    );
  }
}
