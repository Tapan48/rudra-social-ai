"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertOctagon, CalendarClock, CheckCircle2, FileText, Hourglass, PenSquare } from "lucide-react";
import Link from "next/link";

import { PublishTrend } from "@/components/dashboard/publish-trend";
import { StatusBars } from "@/components/dashboard/status-bars";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { PlatformBadge, StatusBadge } from "@/components/ui/status-badge";
import { api } from "@/lib/api";
import { fmtDate, fromNow } from "@/lib/utils";

function StatTile({
  label,
  value,
  icon: Icon,
  hint,
  href,
}: {
  label: string;
  value: number;
  icon: React.ComponentType<{ className?: string }>;
  hint?: string;
  href: string;
}) {
  return (
    <Link href={href}>
      <Card className="h-full p-5 transition-shadow hover:shadow-md">
        <div className="flex items-center justify-between text-sm text-slate-500">
          {label}
          <Icon className="h-4 w-4" />
        </div>
        <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">{value}</p>
        {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      </Card>
    </Link>
  );
}

export default function DashboardPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["dashboard"], queryFn: api.dashboard, refetchInterval: 5000 });

  if (isLoading)
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
        <Skeleton className="h-72 sm:col-span-2 lg:col-span-4" />
      </div>
    );
  if (error || !data) return <p className="text-sm text-rose-600">Could not load the dashboard.</p>;

  const t = data.totals;
  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Your content pipeline at a glance — refreshes every 5 seconds."
        actions={
          <Link href="/posts/new">
            <Button>
              <PenSquare className="h-4 w-4" /> Create post
            </Button>
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Total posts" value={t.total_posts} icon={FileText} href="/posts" hint={`${t.awaiting_approval} awaiting approval`} />
        <StatTile label="Scheduled posts" value={t.scheduled_posts} icon={CalendarClock} href="/posts" />
        <StatTile label="Published posts" value={t.published_posts} icon={CheckCircle2} href="/posts" />
        <StatTile label="Failed jobs" value={t.failed_jobs} icon={AlertOctagon} href="/jobs" hint={`of ${t.total_jobs} publishing jobs`} />
      </div>

      {t.total_posts === 0 ? (
        <div className="mt-6">
          <EmptyState
            title="No posts yet"
            description="Create your first AI-generated post to see your pipeline come alive."
            action={
              <Link href="/posts/new">
                <Button>Create post</Button>
              </Link>
            }
          />
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <Card>
              <CardHeader>
                <CardTitle>Publications · last 7 days</CardTitle>
              </CardHeader>
              <CardContent>
                <PublishTrend data={data.publish_trend} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Publishing jobs by status</CardTitle>
              </CardHeader>
              <CardContent>
                <StatusBars counts={data.jobs_by_status} order={["queued", "scheduled", "processing", "published", "failed"]} />
              </CardContent>
            </Card>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle>Posts by status</CardTitle>
              </CardHeader>
              <CardContent>
                <StatusBars
                  counts={data.posts_by_status}
                  order={["draft", "pending_approval", "approved", "scheduled", "published", "failed", "rejected"]}
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Hourglass className="h-4 w-4" /> Upcoming
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.upcoming.length ? (
                  data.upcoming.map((p) => (
                    <Link key={p.id} href={`/posts/${p.id}`} className="block rounded-lg p-2 -m-2 hover:bg-slate-50">
                      <p className="truncate text-sm font-medium">{p.title || p.topic}</p>
                      <p className="text-xs text-slate-500">
                        {fmtDate(p.scheduled_at)} · {fromNow(p.scheduled_at)}
                      </p>
                    </Link>
                  ))
                ) : (
                  <p className="text-sm text-slate-500">Nothing scheduled.</p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Recent jobs</CardTitle>
                <Link href="/jobs" className="text-xs font-medium text-brand-600 hover:underline">
                  View all
                </Link>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.recent_jobs.length ? (
                  data.recent_jobs.map((j) => (
                    <Link key={j.id} href={`/posts/${j.post_id}`} className="flex items-center gap-2 text-sm">
                      <PlatformBadge platform={j.platform} />
                      <span className="min-w-0 flex-1 truncate">{j.post_title}</span>
                      <StatusBadge status={j.status} />
                    </Link>
                  ))
                ) : (
                  <p className="text-sm text-slate-500">No jobs yet.</p>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </>
  );
}
