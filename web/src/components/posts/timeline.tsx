import { CheckCircle2, FileEdit, RefreshCw, Rocket, Send, XCircle } from "lucide-react";

import type { ApprovalEvent } from "@/lib/types";
import { fmtDate, titleCase } from "@/lib/utils";

const ICON = {
  submitted: Send,
  approved: CheckCircle2,
  rejected: XCircle,
  edited: FileEdit,
  regenerated: RefreshCw,
  publish_requested: Rocket,
};
const COLOR = {
  submitted: "text-amber-600 bg-amber-50",
  approved: "text-emerald-600 bg-emerald-50",
  rejected: "text-rose-600 bg-rose-50",
  edited: "text-slate-600 bg-slate-100",
  regenerated: "text-brand-600 bg-brand-50",
  publish_requested: "text-blue-600 bg-blue-50",
};

export function ApprovalTimeline({ events }: { events: ApprovalEvent[] }) {
  if (!events.length) return <p className="text-sm text-slate-500">No activity yet.</p>;
  return (
    <ol className="space-y-4">
      {events.map((e) => {
        const Icon = ICON[e.action];
        return (
          <li key={e.id} className="flex gap-3">
            <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${COLOR[e.action]}`}>
              <Icon className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0 text-sm">
              <p>
                <span className="font-medium">{titleCase(e.action)}</span>
                <span className="text-slate-500"> · v{e.version}</span>
                {e.actor_name && <span className="text-slate-500"> · {e.actor_name}</span>}
              </p>
              {e.comment && <p className="mt-0.5 break-words text-slate-600">“{e.comment}”</p>}
              <p className="text-xs text-slate-400">{fmtDate(e.created_at)}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
