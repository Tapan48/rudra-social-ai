import { Bookmark, Globe2, Heart, MessageCircle, MoreHorizontal, Send, Share2, ThumbsUp } from "lucide-react";

import type { Platform, PlatformVariant } from "@/lib/types";

function Avatar({ name }: { name: string }) {
  return (
    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-amber-400 to-rose-500 text-sm font-bold text-white">
      {name.slice(0, 1)}
    </div>
  );
}

function ImagePlaceholder({ prompt }: { prompt?: string | null }) {
  return (
    <div className="flex aspect-square w-full items-center justify-center bg-gradient-to-br from-slate-100 via-brand-50 to-fuchsia-50 p-6 text-center">
      <p className="text-xs italic text-slate-500">{prompt ? `🖼️ Suggested image: ${prompt}` : "🖼️ Image"}</p>
    </div>
  );
}

function RichText({ text }: { text: string }) {
  return (
    <p className="whitespace-pre-line break-words text-[13px] leading-relaxed text-slate-800">
      {text.split(/(#[\p{L}\p{N}_]+)/u).map((part, i) =>
        part.startsWith("#") ? (
          <span key={i} className="text-[#00376b]">
            {part}
          </span>
        ) : (
          part
        ),
      )}
    </p>
  );
}

export function PostPreview({
  platform,
  variant,
  businessName,
  imagePrompt,
}: {
  platform: Platform;
  variant?: PlatformVariant;
  businessName: string;
  imagePrompt?: string | null;
}) {
  const text = variant?.text ?? "";
  const handle = businessName
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "");
  if (platform === "instagram") {
    return (
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center gap-2.5 px-3 py-2.5">
          <Avatar name={businessName} />
          <div className="flex-1 text-[13px] font-semibold">{handle}</div>
          <MoreHorizontal className="h-4 w-4 text-slate-500" />
        </div>
        <ImagePlaceholder prompt={imagePrompt} />
        <div className="space-y-2 px-3 py-2.5">
          <div className="flex items-center gap-3.5 text-slate-800">
            <Heart className="h-5 w-5" /> <MessageCircle className="h-5 w-5" /> <Send className="h-5 w-5" />
            <Bookmark className="ml-auto h-5 w-5" />
          </div>
          <div>
            <span className="mr-1 text-[13px] font-semibold">{handle}</span>
            <RichText text={text} />
          </div>
        </div>
      </div>
    );
  }
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center gap-2.5 px-3 py-2.5">
        <Avatar name={businessName} />
        <div className="flex-1">
          <div className="text-[13px] font-semibold">{businessName}</div>
          <div className="flex items-center gap-1 text-[11px] text-slate-500">
            Just now · <Globe2 className="h-3 w-3" />
          </div>
        </div>
        <MoreHorizontal className="h-4 w-4 text-slate-500" />
      </div>
      <div className="px-3 pb-2.5">
        <RichText text={text} />
      </div>
      <ImagePlaceholder prompt={imagePrompt} />
      <div className="grid grid-cols-3 border-t border-slate-100 py-1 text-xs font-medium text-slate-600">
        <span className="flex items-center justify-center gap-1.5 py-1.5"><ThumbsUp className="h-4 w-4" /> Like</span>
        <span className="flex items-center justify-center gap-1.5 py-1.5"><MessageCircle className="h-4 w-4" /> Comment</span>
        <span className="flex items-center justify-center gap-1.5 py-1.5"><Share2 className="h-4 w-4" /> Share</span>
      </div>
    </div>
  );
}
