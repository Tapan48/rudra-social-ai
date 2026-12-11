"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Lightbulb, Sparkles, Wand2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { PlatformBadge } from "@/components/ui/status-badge";
import { api } from "@/lib/api";
import { PLATFORMS, TONES, type Platform, type Tone } from "@/lib/types";
import { cn, errorMessage, titleCase } from "@/lib/utils";

const IDEAS = [
  { topic: "Weekend sourdough launch", audience: "Families and foodies nearby" },
  { topic: "Monday morning motivation with our loyalty card", audience: "Young professionals working nearby" },
  { topic: "Behind the scenes: how we source our beans", audience: "Coffee enthusiasts" },
];

const STEPS = ["Writing copy with OpenAI…", "Checking claims against your verified facts…", "Formatting for each platform…"];

export default function NewPostPage() {
  const router = useRouter();
  const { data: businesses, isLoading } = useQuery({ queryKey: ["businesses"], queryFn: api.businesses });
  const [businessId, setBusinessId] = useState<string>("");
  const [topic, setTopic] = useState("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState<Tone | "">("");
  const [platforms, setPlatforms] = useState<Platform[]>(["instagram", "facebook"]);
  const [extra, setExtra] = useState("");
  const [step, setStep] = useState(0);

  const business = businesses?.find((b) => b.id === (businessId || businesses?.[0]?.id));
  const effectiveTone = (tone || business?.default_tone || "friendly") as Tone;

  const generate = useMutation({
    mutationFn: () => {
      setStep(0);
      const timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 2500);
      return api
        .generate({
          business_id: business!.id,
          topic,
          audience,
          tone: effectiveTone,
          platforms,
          extra_instructions: extra || undefined,
        })
        .finally(() => clearInterval(timer));
    },
    onSuccess: (post) => {
      toast.success("Draft generated — review it before approving");
      router.push(`/posts/${post.id}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (isLoading) return <Skeleton className="h-96 w-full" />;
  if (!businesses?.length)
    return (
      <EmptyState
        title="Add a business first"
        description="Content is generated from your business profile and verified facts."
        action={
          <Link href="/businesses">
            <Button>Add business</Button>
          </Link>
        }
      />
    );

  const toggle = (p: Platform) =>
    setPlatforms((cur) => (cur.includes(p) ? cur.filter((x) => x !== p) : [...cur, p]));

  return (
    <>
      <PageHeader title="Create post" description="Describe what you want to say — AI drafts it, you approve it." />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <Card>
          <CardContent className="space-y-5 py-6">
            <form
              className="space-y-5"
              onSubmit={(e) => {
                e.preventDefault();
                if (!platforms.length) return toast.error("Pick at least one platform");
                generate.mutate();
              }}
            >
              <Field label="Business">
                <Select value={business?.id} onChange={(e) => setBusinessId(e.target.value)}>
                  {businesses.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} — {b.industry}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Topic" hint="What is this post about?">
                <Input
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Weekend sourdough launch"
                  minLength={3}
                  maxLength={300}
                  required
                />
              </Field>
              <Field label="Target audience">
                <Input
                  value={audience}
                  onChange={(e) => setAudience(e.target.value)}
                  placeholder="e.g. Young professionals working nearby"
                  minLength={3}
                  maxLength={300}
                  required
                />
              </Field>
              <div>
                <p className="mb-1.5 text-sm font-medium text-slate-700">Tone</p>
                <div className="flex flex-wrap gap-2">
                  {TONES.map((t) => (
                    <button
                      type="button"
                      key={t}
                      onClick={() => setTone(t)}
                      className={cn(
                        "rounded-full border px-3 py-1 text-sm transition-colors",
                        effectiveTone === t
                          ? "border-brand-500 bg-brand-50 text-brand-700"
                          : "border-slate-200 bg-white text-slate-600 hover:border-slate-300",
                      )}
                    >
                      {titleCase(t)}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <p className="mb-1.5 text-sm font-medium text-slate-700">Platforms</p>
                <div className="flex gap-3">
                  {PLATFORMS.map((p) => (
                    <label
                      key={p}
                      className={cn(
                        "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2",
                        platforms.includes(p) ? "border-brand-500 bg-brand-50/50" : "border-slate-200",
                      )}
                    >
                      <input type="checkbox" checked={platforms.includes(p)} onChange={() => toggle(p)} />
                      <PlatformBadge platform={p} />
                    </label>
                  ))}
                </div>
              </div>
              <Field label="Extra instructions (optional)">
                <Textarea
                  rows={2}
                  value={extra}
                  onChange={(e) => setExtra(e.target.value)}
                  placeholder="e.g. mention the new oat-milk option, keep it under 80 words"
                  maxLength={1000}
                />
              </Field>
              <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
                <p className="text-xs text-slate-500">{generate.isPending ? STEPS[step] : "Takes ~5–10 seconds."}</p>
                <Button type="submit" size="lg" loading={generate.isPending}>
                  <Wand2 className="h-4 w-4" /> Generate with AI
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardContent className="space-y-3">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <Sparkles className="h-4 w-4 text-brand-600" /> Verified facts the AI may use
              </p>
              {business?.verified_facts.length ? (
                <ul className="space-y-1.5 text-sm text-slate-600">
                  {business.verified_facts.map((f) => (
                    <li key={f} className="flex gap-2">
                      <span className="text-emerald-600">✓</span> {f}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">No verified facts — the AI will avoid factual claims.</p>
              )}
              <Link href="/businesses" className="text-xs font-medium text-brand-600 hover:underline">
                Edit business facts →
              </Link>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="space-y-2">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <Lightbulb className="h-4 w-4 text-amber-500" /> Need an idea?
              </p>
              {IDEAS.map((i) => (
                <button
                  key={i.topic}
                  onClick={() => {
                    setTopic(i.topic);
                    setAudience(i.audience);
                  }}
                  className="block w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:border-brand-300 hover:bg-brand-50/40"
                >
                  {i.topic}
                </button>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
