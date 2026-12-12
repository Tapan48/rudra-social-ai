"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Ban,
  CalendarClock,
  CheckCircle2,
  FlaskConical,
  History,
  Pencil,
  RefreshCw,
  Rocket,
  Send,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { ClaimFlags } from "@/components/posts/claim-flags";
import { ContentEditor, type EditValues } from "@/components/posts/content-editor";
import { JobCard } from "@/components/posts/job-card";
import { PostPreview } from "@/components/posts/post-preview";
import { ApprovalTimeline } from "@/components/posts/timeline";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Textarea } from "@/components/ui/form";
import { Modal, Skeleton } from "@/components/ui/misc";
import { PlatformBadge, StatusBadge } from "@/components/ui/status-badge";
import { api } from "@/lib/api";
import type { PostDetail } from "@/lib/types";
import { cn, errorMessage, fmtDate, fromNow, titleCase } from "@/lib/utils";

const EDITABLE = ["draft", "pending_approval", "approved", "rejected"];
const IN_FLIGHT = ["scheduled", "publishing"];
const SOURCE_LABEL = { ai_generated: "AI generated", ai_regenerated: "AI regenerated", user_edit: "Manual edit" };

function localDateTimeValue(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function usePostAction<A>(id: string, fn: (a: A) => Promise<PostDetail>, success: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (p) => {
      qc.setQueryData(["post", id], p);
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(success);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export default function PostDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { data: post, isLoading, error } = useQuery({
    queryKey: ["post", id],
    queryFn: () => api.post(id),
    refetchInterval: (q) => {
      const p = q.state.data as PostDetail | undefined;
      return p && (IN_FLIGHT.includes(p.status) || p.jobs.some((j) => j.status === "queued" || j.status === "processing"))
        ? 2000
        : false;
    },
  });

  const [editing, setEditing] = useState(false);
  const [instruction, setInstruction] = useState("");
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [scheduleAt, setScheduleAt] = useState(() => localDateTimeValue(new Date(Date.now() + 5 * 60_000)));
  const [viewVersion, setViewVersion] = useState<number | null>(null);

  const regenerate = usePostAction(id, (ins: string) => api.regenerate(id, ins), "New version generated");
  const save = usePostAction(id, (v: EditValues) => api.edit(id, v), "Saved as a new version");
  const submit = usePostAction(id, () => api.submit(id), "Sent for approval");
  const approve = usePostAction(id, () => api.approve(id), "Approved — ready to publish");
  const reject = usePostAction(id, (reason: string) => api.reject(id, reason), "Post rejected");
  const publishNow = usePostAction(id, () => api.publish(id, { mode: "now" }), "Publishing started in the background");
  const schedule = usePostAction(
    id,
    (at: string) => api.publish(id, { mode: "schedule", scheduled_at: new Date(at).toISOString() }),
    "Post scheduled",
  );
  const cancel = usePostAction(id, () => api.cancelSchedule(id), "Schedule cancelled");
  const simulate = usePostAction(id, (on: boolean) => api.simulateFailure(id, on), "Updated failure simulation");
  const retry = useMutation({
    mutationFn: (jobId: string) => api.retryJob(jobId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["post", id] });
      toast.success("Retry queued");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (isLoading) return <Skeleton className="h-[600px] w-full" />;
  if (error || !post) return <p className="text-sm text-rose-600">Could not load post: {errorMessage(error)}</p>;

  const editable = EDITABLE.includes(post.status);
  const highFlags = post.claim_flags.filter((f) => f.severity === "high").length;
  const canDecide = post.status === "draft" || post.status === "pending_approval";
  const isApprovedVersion = post.approved_version === post.version;
  const shown = viewVersion ? post.versions.find((v) => v.version === viewVersion) : null;
  const variants = shown?.platform_variants ?? post.platform_variants;

  return (
    <>
      <Link href="/posts" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> All posts
      </Link>

      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={post.status} />
            <span className="text-xs text-slate-500">
              v{post.version}
              {isApprovedVersion && " · approved version"}
            </span>
            {post.platforms.map((p) => (
              <PlatformBadge key={p} platform={p} />
            ))}
          </div>
          <h1 className="mt-2 truncate text-2xl font-semibold tracking-tight">{post.title || post.topic}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {post.business_name} · {titleCase(post.tone)} tone · for {post.audience}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {post.status === "draft" && (
            <Button variant="secondary" onClick={() => submit.mutate(undefined)} loading={submit.isPending}>
              <Send className="h-4 w-4" /> Submit for approval
            </Button>
          )}
          {canDecide && (
            <>
              <Button variant="outlineDanger" onClick={() => setRejectOpen(true)}>
                <XCircle className="h-4 w-4" /> Reject
              </Button>
              <Button
                variant="success"
                onClick={() => approve.mutate(undefined)}
                loading={approve.isPending}
                disabled={highFlags > 0}
                title={highFlags ? "Resolve high-severity claims first" : undefined}
              >
                <CheckCircle2 className="h-4 w-4" /> Approve v{post.version}
              </Button>
            </>
          )}
          {post.status === "approved" && (
            <>
              <Button variant="secondary" onClick={() => setScheduleOpen(true)}>
                <CalendarClock className="h-4 w-4" /> Schedule
              </Button>
              <Button onClick={() => publishNow.mutate(undefined)} loading={publishNow.isPending}>
                <Rocket className="h-4 w-4" /> Publish now
              </Button>
            </>
          )}
          {post.status === "scheduled" && (
            <Button variant="outlineDanger" onClick={() => cancel.mutate(undefined)} loading={cancel.isPending}>
              <Ban className="h-4 w-4" /> Cancel schedule
            </Button>
          )}
        </div>
      </div>

      {post.status === "rejected" && (
        <div className="mb-6 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          Rejected: “{post.approval_events.find((e) => e.action === "rejected")?.comment}”. Edit or regenerate, then
          resubmit.
        </div>
      )}
      {post.status === "draft" && highFlags > 0 && (
        <div className="mb-6 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          Approval is blocked: this version contains {highFlags} high-severity unsupported claim
          {highFlags > 1 ? "s" : ""}. Edit or regenerate the content.
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>
                {shown ? `Viewing version ${shown.version} (${SOURCE_LABEL[shown.source]})` : "Content"}
              </CardTitle>
              <div className="flex gap-2">
                {shown && (
                  <Button size="sm" variant="ghost" onClick={() => setViewVersion(null)}>
                    Back to current
                  </Button>
                )}
                {editable && !editing && !shown && (
                  <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                )}
              </div>
            </CardHeader>
            <CardContent>
              {editing ? (
                <ContentEditor
                  post={post}
                  saving={save.isPending}
                  onCancel={() => setEditing(false)}
                  onSave={(v) => save.mutate(v, { onSuccess: () => setEditing(false) })}
                />
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {post.platforms.map((p) => (
                    <div key={p} className="space-y-2">
                      <div className="flex items-center justify-between text-xs text-slate-500">
                        <PlatformBadge platform={p} />
                        <span>{variants[p]?.char_count ?? 0} chars</span>
                      </div>
                      <PostPreview
                        platform={p}
                        variant={variants[p]}
                        businessName={post.business_name ?? "Business"}
                        imagePrompt={post.image_prompt}
                      />
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {editable && !editing && (
            <Card>
              <CardHeader>
                <CardTitle>Regenerate with AI</CardTitle>
              </CardHeader>
              <CardContent>
                <form
                  className="flex flex-col gap-2 sm:flex-row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    regenerate.mutate(instruction, { onSuccess: () => setInstruction("") });
                  }}
                >
                  <Input
                    value={instruction}
                    onChange={(e) => setInstruction(e.target.value)}
                    placeholder="Optional direction, e.g. “shorter and more playful”, “mention oat milk”"
                    maxLength={1000}
                  />
                  <Button type="submit" variant="secondary" loading={regenerate.isPending} className="shrink-0">
                    <RefreshCw className="h-4 w-4" /> Regenerate
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}

          {post.jobs.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Publishing jobs</CardTitle>
                {IN_FLIGHT.includes(post.status) && (
                  <span className="text-xs text-slate-500">Live — refreshing every 2s</span>
                )}
              </CardHeader>
              <CardContent className="space-y-3">
                {post.jobs.map((j) => (
                  <JobCard
                    key={j.id}
                    job={j}
                    onRetry={() => retry.mutate(j.id)}
                    retrying={retry.isPending && retry.variables === j.id}
                  />
                ))}
              </CardContent>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Claim check</CardTitle>
            </CardHeader>
            <CardContent>
              <ClaimFlags flags={shown?.claim_flags ?? post.claim_flags} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Brief</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p>
                <span className="text-slate-500">Topic:</span> {post.topic}
              </p>
              <p>
                <span className="text-slate-500">Audience:</span> {post.audience}
              </p>
              {post.extra_instructions && (
                <p>
                  <span className="text-slate-500">Instructions:</span> {post.extra_instructions}
                </p>
              )}
              {post.scheduled_at && (
                <p>
                  <span className="text-slate-500">Scheduled:</span> {fmtDate(post.scheduled_at)} (
                  {fromNow(post.scheduled_at)})
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <History className="h-4 w-4" /> Versions
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-1.5">
              {post.versions.map((v) => (
                <button
                  key={v.id}
                  onClick={() => setViewVersion(v.version === post.version ? null : v.version)}
                  className={cn(
                    "flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-sm hover:bg-slate-50",
                    (viewVersion ?? post.version) === v.version && "bg-brand-50/60",
                  )}
                >
                  <span>
                    <span className="font-medium">v{v.version}</span>{" "}
                    <span className="text-slate-500">{SOURCE_LABEL[v.source]}</span>
                    {v.instruction && <span className="block truncate text-xs text-slate-400">“{v.instruction}”</span>}
                  </span>
                  <span className="shrink-0 text-xs text-slate-400">{fromNow(v.created_at)}</span>
                </button>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Approval history</CardTitle>
            </CardHeader>
            <CardContent>
              <ApprovalTimeline events={post.approval_events} />
            </CardContent>
          </Card>

          <Card className="border-dashed">
            <CardContent className="flex items-start gap-3">
              <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
              <div className="flex-1 text-sm">
                <p className="font-medium">Simulate provider failure</p>
                <p className="text-xs text-slate-500">
                  Makes the MOCK publisher return 503s for this post to demonstrate automatic retries with backoff.
                </p>
              </div>
              <input
                type="checkbox"
                className="mt-1 h-4 w-4"
                aria-label="Simulate provider failure"
                checked={post.simulate_failure}
                onChange={(e) => simulate.mutate(e.target.checked)}
              />
            </CardContent>
          </Card>
        </div>
      </div>

      <Modal
        open={rejectOpen}
        onClose={() => setRejectOpen(false)}
        title="Reject this post"
        footer={
          <>
            <Button variant="secondary" onClick={() => setRejectOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={reject.isPending}
              disabled={rejectReason.trim().length < 3}
              onClick={() =>
                reject.mutate(rejectReason, {
                  onSuccess: () => {
                    setRejectOpen(false);
                    setRejectReason("");
                  },
                })
              }
            >
              Reject
            </Button>
          </>
        }
      >
        <Field label="Reason" hint="Shown in the approval history.">
          <Textarea rows={3} value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} autoFocus />
        </Field>
      </Modal>

      <Modal
        open={scheduleOpen}
        onClose={() => setScheduleOpen(false)}
        title="Schedule publishing"
        footer={
          <>
            <Button variant="secondary" onClick={() => setScheduleOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={schedule.isPending}
              onClick={() => schedule.mutate(scheduleAt, { onSuccess: () => setScheduleOpen(false) })}
            >
              <CalendarClock className="h-4 w-4" /> Schedule
            </Button>
          </>
        }
      >
        <Field label="Publish at (your local time)" hint="Must be at least 30 seconds from now and within 90 days.">
          <Input type="datetime-local" value={scheduleAt} onChange={(e) => setScheduleAt(e.target.value)} />
        </Field>
        <div className="mt-3 flex flex-wrap gap-2">
          {[2, 60, 24 * 60].map((m) => (
            <button
              key={m}
              className="rounded-full border border-slate-200 px-2.5 py-1 text-xs hover:bg-slate-50"
              onClick={() => setScheduleAt(localDateTimeValue(new Date(Date.now() + m * 60_000)))}
            >
              +{m < 60 ? `${m} min` : m < 1440 ? "1 hour" : "1 day"}
            </button>
          ))}
        </div>
      </Modal>
    </>
  );
}
