"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/form";
import type { PostDetail } from "@/lib/types";

export interface EditValues {
  title: string;
  caption: string;
  cta: string;
  hashtags: string[];
}

export function ContentEditor({
  post,
  saving,
  onSave,
  onCancel,
}: {
  post: PostDetail;
  saving: boolean;
  onSave: (v: EditValues) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(post.title);
  const [caption, setCaption] = useState(post.caption);
  const [cta, setCta] = useState(post.cta);
  const [tags, setTags] = useState(post.hashtags.join(" "));
  const hashtags = tags.split(/[\s,]+/).filter(Boolean);
  const igLen = caption.length + cta.length + hashtags.join(" ").length + 4;

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ title, caption, cta, hashtags });
      }}
    >
      <Field label="Internal title">
        <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
      </Field>
      <Field label="Caption" hint={`${igLen} / 2200 characters (Instagram limit)`}>
        <Textarea rows={8} value={caption} onChange={(e) => setCaption(e.target.value)} required maxLength={5000} />
      </Field>
      <Field label="Call to action">
        <Input value={cta} onChange={(e) => setCta(e.target.value)} maxLength={300} />
      </Field>
      <Field label="Hashtags" hint={`${hashtags.length} / 30 · separate with spaces`}>
        <Textarea rows={2} value={tags} onChange={(e) => setTags(e.target.value)} />
      </Field>
      <p className="text-xs text-slate-500">Saving creates a new version, re-checks claims and resets approval.</p>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" loading={saving}>
          Save new version
        </Button>
      </div>
    </form>
  );
}
