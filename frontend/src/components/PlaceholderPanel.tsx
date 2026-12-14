import type { ReactNode } from "react";

interface PlaceholderPanelProps {
  title: string;
  description: string;
  todoOwner?: string;
  children?: ReactNode;
}

export function PlaceholderPanel({
  title,
  description,
  todoOwner = "Member 5 — Frontend",
  children,
}: PlaceholderPanelProps) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-white">{title}</h2>
        <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
          Scaffold Placeholder · {todoOwner}
        </span>
      </div>
      <p className="mt-1 text-sm text-slate-400">{description}</p>
      {children ? <div className="mt-4">{children}</div> : null}
    </section>
  );
}
