"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Plus, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { PageHeader, Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { TONES, type Business, type Tone } from "@/lib/types";
import { errorMessage, titleCase } from "@/lib/utils";

type Draft = Pick<Business, "name" | "industry" | "description" | "location" | "website" | "verified_facts"> & {
  default_tone: Tone;
};

const EMPTY: Draft = { name: "", industry: "", description: "", location: "", website: "", verified_facts: [], default_tone: "friendly" };

function BusinessForm({ initial, onDone }: { initial?: Business; onDone: () => void }) {
  const qc = useQueryClient();
  const [d, setD] = useState<Draft>(initial ? { ...initial } : EMPTY);
  const [fact, setFact] = useState("");
  const save = useMutation({
    mutationFn: () => (initial ? api.updateBusiness(initial.id, d) : api.createBusiness(d)),
    onSuccess: () => {
      toast.success(initial ? "Business updated" : "Business added");
      qc.invalidateQueries({ queryKey: ["businesses"] });
      onDone();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));
  const addFact = () => {
    const f = fact.trim();
    if (f && !d.verified_facts.includes(f)) set("verified_facts", [...d.verified_facts, f]);
    setFact("");
  };

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name">
          <Input value={d.name} onChange={(e) => set("name", e.target.value)} required minLength={2} />
        </Field>
        <Field label="Industry">
          <Input value={d.industry} onChange={(e) => set("industry", e.target.value)} required minLength={2} />
        </Field>
        <Field label="Location">
          <Input value={d.location ?? ""} onChange={(e) => set("location", e.target.value)} />
        </Field>
        <Field label="Default tone">
          <Select value={d.default_tone} onChange={(e) => set("default_tone", e.target.value as Tone)}>
            {TONES.map((t) => (
              <option key={t} value={t}>
                {titleCase(t)}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label="Description">
        <Textarea rows={2} value={d.description} onChange={(e) => set("description", e.target.value)} />
      </Field>
      <Field label="Verified facts" hint="Only these claims can appear in AI content — anything else gets flagged.">
        <div className="flex gap-2">
          <Input
            value={fact}
            onChange={(e) => setFact(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addFact();
              }
            }}
            placeholder="e.g. Open daily 7am to 10pm"
          />
          <Button type="button" variant="secondary" onClick={addFact}>
            Add
          </Button>
        </div>
      </Field>
      <ul className="flex flex-wrap gap-2">
        {d.verified_facts.map((f) => (
          <li key={f} className="flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs text-emerald-800 ring-1 ring-emerald-200">
            {f}
            <button type="button" aria-label={`Remove ${f}`} onClick={() => set("verified_facts", d.verified_facts.filter((x) => x !== f))}>
              <X className="h-3 w-3" />
            </button>
          </li>
        ))}
      </ul>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={save.isPending}>
          Save
        </Button>
      </div>
    </form>
  );
}

export default function BusinessesPage() {
  const { data, isLoading } = useQuery({ queryKey: ["businesses"], queryFn: api.businesses });
  const [editing, setEditing] = useState<string | "new" | null>(null);

  return (
    <>
      <PageHeader
        title="Businesses"
        description="Brand profiles and the verified facts the AI is allowed to use."
        actions={
          <Button onClick={() => setEditing("new")}>
            <Plus className="h-4 w-4" /> Add business
          </Button>
        }
      />
      {editing === "new" && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>New business</CardTitle>
          </CardHeader>
          <CardContent>
            <BusinessForm onDone={() => setEditing(null)} />
          </CardContent>
        </Card>
      )}
      {isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {data?.map((b) => (
            <Card key={b.id}>
              <CardHeader>
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                    <Building2 className="h-4 w-4" />
                  </span>
                  <div>
                    <CardTitle>{b.name}</CardTitle>
                    <p className="text-xs text-slate-500">
                      {b.industry}
                      {b.location && ` · ${b.location}`} · {titleCase(b.default_tone)} tone
                    </p>
                  </div>
                </div>
                {editing !== b.id && (
                  <Button size="sm" variant="secondary" onClick={() => setEditing(b.id)}>
                    Edit
                  </Button>
                )}
              </CardHeader>
              <CardContent>
                {editing === b.id ? (
                  <BusinessForm initial={b} onDone={() => setEditing(null)} />
                ) : (
                  <>
                    <p className="text-sm text-slate-600">{b.description || "No description."}</p>
                    <p className="mt-4 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <ShieldCheck className="h-3.5 w-3.5" /> Verified facts
                    </p>
                    <ul className="mt-2 space-y-1 text-sm">
                      {b.verified_facts.length ? (
                        b.verified_facts.map((f) => (
                          <li key={f} className="flex gap-2">
                            <span className="text-emerald-600">✓</span> {f}
                          </li>
                        ))
                      ) : (
                        <li className="text-slate-500">None — the AI will avoid factual claims.</li>
                      )}
                    </ul>
                  </>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
