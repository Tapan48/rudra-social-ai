import { CheckCircle2, Clock, Loader2, XCircle, CalendarClock, FileEdit, Send, Ban, AlertTriangle } from "lucide-react";

import type { JobStatus, PostStatus } from "@/lib/types";
import { cn, titleCase } from "@/lib/utils";

type AnyStatus = PostStatus | JobStatus;

const STYLES: Record<AnyStatus, { cls: string; Icon: React.ComponentType<{ className?: string }> }> = {
  draft: { cls: "bg-slate-100 text-slate-700 ring-slate-200", Icon: FileEdit },
  pending_approval: { cls: "bg-amber-50 text-amber-800 ring-amber-200", Icon: Send },
  approved: { cls: "bg-sky-50 text-sky-800 ring-sky-200", Icon: CheckCircle2 },
  rejected: { cls: "bg-rose-50 text-rose-700 ring-rose-200", Icon: Ban },
  queued: { cls: "bg-slate-100 text-slate-700 ring-slate-200", Icon: Clock },
  scheduled: { cls: "bg-violet-50 text-violet-700 ring-violet-200", Icon: CalendarClock },
  processing: { cls: "bg-blue-50 text-blue-700 ring-blue-200", Icon: Loader2 },
  publishing: { cls: "bg-blue-50 text-blue-700 ring-blue-200", Icon: Loader2 },
  published: { cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", Icon: CheckCircle2 },
  partially_failed: { cls: "bg-orange-50 text-orange-700 ring-orange-200", Icon: AlertTriangle },
  failed: { cls: "bg-rose-50 text-rose-700 ring-rose-200", Icon: XCircle },
};

export function StatusBadge({ status, className }: { status: AnyStatus; className?: string }) {
  const s = STYLES[status] ?? STYLES.draft;
  const spin = status === "processing" || status === "publishing";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        s.cls,
        className,
      )}
    >
      <s.Icon className={cn("h-3 w-3", spin && "animate-spin")} />
      {titleCase(status)}
    </span>
  );
}

export function PlatformBadge({ platform }: { platform: string }) {
  const ig = platform === "instagram";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-semibold",
        ig ? "bg-gradient-to-r from-fuchsia-500 to-orange-400 text-white" : "bg-[#1877F2] text-white",
      )}
    >
      {ig ? "Instagram" : "Facebook"}
    </span>
  );
}
