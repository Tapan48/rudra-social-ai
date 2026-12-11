"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { PenSquare, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { PlatformBadge, StatusBadge } from "@/components/ui/status-badge";
import { api } from "@/lib/api";
import type { PostStatus } from "@/lib/types";
import { cn, fmtDate, fromNow, titleCase } from "@/lib/utils";

const FILTERS: { label: string; statuses: PostStatus[] }[] = [
  { label: "All", statuses: [] },
  { label: "Needs review", statuses: ["draft", "pending_approval"] },
  { label: "Approved", statuses: ["approved"] },
  { label: "Scheduled", statuses: ["scheduled"] },
  { label: "Published", statuses: ["published"] },
  { label: "Failed", statuses: ["failed", "partially_failed"] },
  { label: "Rejected", statuses: ["rejected"] },
];

export default function PostsPage() {
  const [filter, setFilter] = useState(0);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["posts", filter, q, page],
    queryFn: () => api.posts({ status: FILTERS[filter].statuses, q, page }),
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
  });

  return (
    <>
      <PageHeader
        title="Posts"
        description="Drafts, approvals, schedules and publishing history."
        actions={
          <Link href="/posts/new">
            <Button>
              <PenSquare className="h-4 w-4" /> Create post
            </Button>
          </Link>
        }
      />
      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f, i) => (
            <button
              key={f.label}
              onClick={() => {
                setFilter(i);
                setPage(1);
              }}
              className={cn(
                "rounded-full px-3 py-1 text-sm transition-colors",
                filter === i ? "bg-slate-900 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50",
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className="relative lg:w-72">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            className="pl-9"
            placeholder="Search topic or caption…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </div>

      {isLoading ? (
        <Skeleton className="h-80 w-full" />
      ) : !data?.items.length ? (
        <EmptyState
          title="No posts here yet"
          description="Generate your first AI post — it will appear here for review."
          action={
            <Link href="/posts/new">
              <Button>Create post</Button>
            </Link>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-100 bg-slate-50/60 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Post</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Platforms</th>
                  <th className="px-4 py-3 font-medium">Schedule / published</th>
                  <th className="px-4 py-3 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/60">
                    <td className="max-w-md px-4 py-3">
                      <Link href={`/posts/${p.id}`} className="font-medium text-slate-900 hover:text-brand-700">
                        {p.title || p.topic}
                      </Link>
                      <p className="truncate text-xs text-slate-500">
                        {p.business_name} · v{p.version} · {titleCase(p.tone)}
                        {p.claim_flags.some((f) => f.severity === "high") && (
                          <span className="ml-1 text-rose-600">· claims flagged</span>
                        )}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={p.status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1">
                        {p.platforms.map((pl) => (
                          <PlatformBadge key={pl} platform={pl} />
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {p.published_at ? fmtDate(p.published_at) : p.scheduled_at ? fmtDate(p.scheduled_at) : "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-500">{fromNow(p.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.total > data.page_size && (
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
              <span>
                {data.total} posts · page {data.page} of {Math.ceil(data.total / data.page_size)}
              </span>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={page === 1} onClick={() => setPage((x) => x - 1)}>
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page * data.page_size >= data.total}
                  onClick={() => setPage((x) => x + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </>
  );
}
