"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { JobCard } from "@/components/posts/job-card";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api";
import type { JobStatus } from "@/lib/types";
import { cn, errorMessage, titleCase } from "@/lib/utils";

const STATUSES: (JobStatus | "all")[] = ["all", "queued", "scheduled", "processing", "published", "failed"];

export default function JobsPage() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<JobStatus | "all">("all");
  const { data, isLoading } = useQuery({
    queryKey: ["jobs", status],
    queryFn: () => api.jobs({ status: status === "all" ? undefined : [status] }),
    placeholderData: keepPreviousData,
    refetchInterval: 3000,
  });
  const retry = useMutation({
    mutationFn: api.retryJob,
    onSuccess: () => {
      toast.success("Retry queued");
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <>
      <PageHeader
        title="Publishing jobs"
        description="Every background publish attempt, with retries, idempotency keys and errors. Live-refreshing."
      />
      <div className="mb-4 flex flex-wrap gap-1.5">
        {STATUSES.map((s) => (
          <button
            key={s}
            onClick={() => setStatus(s)}
            className={cn(
              "rounded-full px-3 py-1 text-sm",
              status === s ? "bg-slate-900 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50",
            )}
          >
            {titleCase(s)}
          </button>
        ))}
      </div>
      {isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : !data?.items.length ? (
        <EmptyState title="No jobs" description="Jobs appear when an approved post is published or scheduled." />
      ) : (
        <div className="space-y-3">
          {data.items.map((j) => (
            <Card key={j.id}>
              <CardContent className="space-y-2">
                <Link href={`/posts/${j.post_id}`} className="text-sm font-medium hover:text-brand-700">
                  {j.post_title}
                </Link>
                <JobCard job={j} onRetry={() => retry.mutate(j.id)} retrying={retry.isPending && retry.variables === j.id} />
              </CardContent>
            </Card>
          ))}
          <p className="text-center text-xs text-slate-400">Showing {data.items.length} of {data.total}</p>
        </div>
      )}
    </>
  );
}
