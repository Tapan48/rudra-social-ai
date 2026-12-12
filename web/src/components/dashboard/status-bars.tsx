import { StatusBadge } from "@/components/ui/status-badge";
import type { JobStatus, PostStatus } from "@/lib/types";

/** Single-series magnitude bars; identity comes from the status badge label, not color. */
export function StatusBars<S extends PostStatus | JobStatus>({ counts, order }: { counts: Record<S, number>; order: S[] }) {
  const max = Math.max(1, ...order.map((s) => counts[s] ?? 0));
  return (
    <ul className="space-y-2.5">
      {order.map((s) => {
        const n = counts[s] ?? 0;
        return (
          <li key={s} className="grid grid-cols-[150px_1fr_32px] items-center gap-3" title={`${s}: ${n}`}>
            <StatusBadge status={s} className="justify-self-start whitespace-nowrap" />
            <div className="h-2 rounded-full bg-slate-100">
              <div className="h-2 rounded-full bg-[#257de0]" style={{ width: `${(n / max) * 100}%` }} />
            </div>
            <span className="text-right text-sm tabular-nums text-slate-700">{n}</span>
          </li>
        );
      })}
    </ul>
  );
}
