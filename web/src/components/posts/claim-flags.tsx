import { AlertTriangle, Bot, ShieldCheck, ScanSearch } from "lucide-react";

import type { ClaimFlag } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEV = {
  high: "border-rose-200 bg-rose-50 text-rose-800",
  medium: "border-amber-200 bg-amber-50 text-amber-800",
  low: "border-slate-200 bg-slate-50 text-slate-700",
};

export function ClaimFlags({ flags }: { flags: ClaimFlag[] }) {
  if (!flags.length) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-sm text-emerald-800">
        <ShieldCheck className="h-4 w-4" /> No unsupported business claims detected.
      </div>
    );
  }
  const high = flags.filter((f) => f.severity === "high").length;
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
        <AlertTriangle className={cn("h-4 w-4", high ? "text-rose-600" : "text-amber-600")} />
        {flags.length} claim{flags.length > 1 ? "s" : ""} to review
        {high > 0 && <span className="text-rose-600">· {high} blocking approval</span>}
      </div>
      <ul className="space-y-1.5">
        {flags.map((f, i) => (
          <li key={i} className={cn("rounded-lg border px-3 py-2 text-xs", SEV[f.severity])}>
            <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wide">
              {f.source === "ai" ? <Bot className="h-3.5 w-3.5" /> : <ScanSearch className="h-3.5 w-3.5" />}
              {f.severity} · {f.source === "ai" ? "AI reviewer" : "Rule check"}
            </div>
            <p className="mt-1">{f.reason}</p>
            <p className="mt-0.5 italic opacity-80">{f.text}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
