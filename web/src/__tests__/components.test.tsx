import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ClaimFlags } from "@/components/posts/claim-flags";
import { PostPreview } from "@/components/posts/post-preview";
import { PlatformBadge, StatusBadge } from "@/components/ui/status-badge";

describe("StatusBadge", () => {
  it.each([
    ["queued", "Queued"],
    ["scheduled", "Scheduled"],
    ["processing", "Processing"],
    ["published", "Published"],
    ["failed", "Failed"],
    ["pending_approval", "Pending Approval"],
  ] as const)("renders %s with a readable label", (status, label) => {
    expect(renderToStaticMarkup(<StatusBadge status={status} />)).toContain(label);
  });

  it("animates in-flight statuses only", () => {
    expect(renderToStaticMarkup(<StatusBadge status="processing" />)).toContain("animate-spin");
    expect(renderToStaticMarkup(<StatusBadge status="published" />)).not.toContain("animate-spin");
  });
});

describe("PlatformBadge", () => {
  it("names the platform (identity is never colour alone)", () => {
    expect(renderToStaticMarkup(<PlatformBadge platform="instagram" />)).toContain("Instagram");
    expect(renderToStaticMarkup(<PlatformBadge platform="facebook" />)).toContain("Facebook");
  });
});

describe("PostPreview", () => {
  const variant = { text: "Fresh bakes daily ☕\n\n#Coffee #Café", hashtags: ["#Coffee"], char_count: 30 };

  it("builds an accent-free Instagram handle and highlights hashtags", () => {
    const html = renderToStaticMarkup(
      <PostPreview platform="instagram" variant={variant} businessName="Brew & Bean Café" />,
    );
    expect(html).toContain("brewbeancafe");
    expect(html).toMatch(/<span class="text-\[#00376b\]">#Coffee<\/span>/);
  });

  it("shows the business name on Facebook", () => {
    const html = renderToStaticMarkup(<PostPreview platform="facebook" variant={variant} businessName="PulseFit" />);
    expect(html).toContain("PulseFit");
    expect(html).toContain("Like");
  });
});

describe("ClaimFlags", () => {
  it("shows an all-clear state", () => {
    expect(renderToStaticMarkup(<ClaimFlags flags={[]} />)).toContain("No unsupported business claims");
  });

  it("counts blocking (high) flags", () => {
    const html = renderToStaticMarkup(
      <ClaimFlags
        flags={[
          { text: "…guaranteed…", reason: "Absolute guarantee", severity: "high", source: "rules" },
          { text: "…the best…", reason: "Superlative", severity: "medium", source: "ai" },
        ]}
      />,
    );
    expect(html).toContain("2 claims to review");
    expect(html).toContain("1 blocking approval");
    expect(html).toContain("AI reviewer");
  });
});
