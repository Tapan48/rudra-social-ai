"use client";

import { ExternalLink, KeyRound, RotateCcw } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { PlatformBadge, StatusBadge } from "@/components/ui/status-badge";
import type { Job } from "@/lib/types";
import { cn, fmtDate, fromNow } from "@/lib/utils";

export function JobCard({ job, onRetry, retrying }: { job: Job; onRetry?: () => void; retrying?: boolean }) {
  const [showLog, setShowLog] = useState(false);
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <PlatformBadge platform={job.platform} />
        <StatusBadge status={job.status} />
        <span className="text-xs text-slate-500">
          attempt {job.attempts}/{job.max_attempts}
        </span>
        <div className="ml-auto flex items-center gap-2">
          {job.external_url && (
            <a
              href={job.external_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
              title="Mock URL (simulated provider)"
            >
              {job.external_id} <ExternalLink className="h-3 w-3" />
            </a>
          )}
          {job.status === "failed" && onRetry && (
            <Button size="sm" variant="secondary" onClick={onRetry} loading={retrying}>
              <RotateCcw className="h-3.5 w-3.5" /> Retry
            </Button>
          )}
        </div>
      </div>
      <div className="mt-2 grid gap-x-4 gap-y-1 text-xs text-slate-500 sm:grid-cols-2">
        <span>
          {job.status === "published" ? "Published" : job.status === "failed" ? "Last run" : "Runs"}{" "}
          {job.status === "published" ? fromNow(job.published_at) : `${fmtDate(job.run_at)} (${fromNow(job.run_at)})`}
        </span>
        <span className="flex items-center gap-1 truncate font-mono" title="Idempotency key">
          <KeyRound className="h-3 w-3 shrink-0" /> {job.idempotency_key.slice(0, 16)}…
        </span>
      </div>
      {job.last_error && job.status !== "published" && (
        <p className="mt-2 rounded-md bg-rose-50 px-2 py-1.5 text-xs text-rose-700">{job.last_error}</p>
      )}
      {!!job.attempt_logs?.length && (
        <button className="mt-2 text-xs font-medium text-slate-500 hover:text-slate-800" onClick={() => setShowLog((v) => !v)}>
          {showLog ? "Hide" : "Show"} attempt log ({job.attempt_logs.length})
        </button>
      )}
      {showLog && (
        <ol className="mt-2 space-y-1 border-l-2 border-slate-100 pl-3">
          {job.attempt_logs?.map((a) => (
            <li key={a.attempt_no} className="text-xs">
              <span className={cn("font-medium", a.outcome === "failure" ? "text-rose-600" : "text-emerald-600")}>
                #{a.attempt_no} {a.outcome.replace("_", " ")}
              </span>{" "}
              <span className="text-slate-400">
                {fmtDate(a.started_at, "HH:mm:ss")} · {a.duration_ms}ms
              </span>
              {a.error && <span className="block text-slate-500">{a.error}</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
