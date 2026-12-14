export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div
      className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5"
      aria-busy="true"
      aria-label="Loading metrics"
    >
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="h-28 animate-pulse rounded-xl border border-[#E2E8F0] bg-white p-5"
        >
          <div className="h-3 w-24 rounded bg-slate-200" />
          <div className="mt-4 h-7 w-20 rounded bg-slate-200" />
          <div className="mt-2 h-2.5 w-32 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonPanel({ heightClass = "h-56" }: { heightClass?: string }) {
  return (
    <div
      className={`animate-pulse rounded-xl border border-[#E2E8F0] bg-white p-5 ${heightClass}`}
      aria-busy="true"
      aria-label="Loading panel"
    >
      <div className="h-4 w-48 rounded bg-slate-200" />
      <div className="mt-4 h-3 w-full rounded bg-slate-100" />
      <div className="mt-2 h-3 w-5/6 rounded bg-slate-100" />
      <div className="mt-2 h-3 w-2/3 rounded bg-slate-100" />
    </div>
  );
}
