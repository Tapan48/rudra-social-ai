export type Platform = "facebook" | "instagram";
export type Tone = "professional" | "friendly" | "playful" | "inspirational" | "bold" | "informative";
export type PostStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "rejected"
  | "scheduled"
  | "publishing"
  | "published"
  | "partially_failed"
  | "failed";
export type JobStatus = "queued" | "scheduled" | "processing" | "published" | "failed";

export interface User {
  id: string;
  email: string;
  name: string;
}

export interface Business {
  id: string;
  name: string;
  industry: string;
  description: string;
  website: string | null;
  location: string | null;
  verified_facts: string[];
  default_tone: Tone;
  created_at: string;
}

export interface ClaimFlag {
  text: string;
  reason: string;
  severity: "low" | "medium" | "high";
  source: "rules" | "ai";
}

export interface PlatformVariant {
  text: string;
  hashtags: string[];
  char_count: number;
}

export interface PostVersion {
  id: string;
  version: number;
  title: string;
  caption: string;
  hashtags: string[];
  cta: string;
  platform_variants: Record<string, PlatformVariant>;
  claim_flags: ClaimFlag[];
  source: "ai_generated" | "ai_regenerated" | "user_edit";
  instruction: string | null;
  created_at: string;
}

export interface ApprovalEvent {
  id: string;
  version: number;
  action: "submitted" | "approved" | "rejected" | "edited" | "regenerated" | "publish_requested";
  comment: string | null;
  actor_name: string | null;
  created_at: string;
}

export interface JobAttempt {
  attempt_no: number;
  outcome: "success" | "failure" | "duplicate_skipped";
  error: string | null;
  duration_ms: number | null;
  started_at: string;
  finished_at: string;
}

export interface Job {
  id: string;
  post_id: string;
  platform: Platform;
  post_version: number;
  status: JobStatus;
  run_at: string;
  attempts: number;
  max_attempts: number;
  idempotency_key: string;
  external_id: string | null;
  external_url: string | null;
  last_error: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  attempt_logs?: JobAttempt[];
  post_title?: string | null;
}

export interface Post {
  id: string;
  business_id: string;
  business_name: string | null;
  topic: string;
  audience: string;
  tone: Tone;
  platforms: Platform[];
  extra_instructions: string | null;
  title: string;
  caption: string;
  hashtags: string[];
  cta: string;
  platform_variants: Record<string, PlatformVariant>;
  image_prompt: string | null;
  claim_flags: ClaimFlag[];
  status: PostStatus;
  version: number;
  approved_version: number | null;
  scheduled_at: string | null;
  published_at: string | null;
  simulate_failure: boolean;
  created_at: string;
  updated_at: string;
}

export interface PostDetail extends Post {
  versions: PostVersion[];
  approval_events: ApprovalEvent[];
  jobs: Job[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Dashboard {
  totals: Record<
    "total_posts" | "scheduled_posts" | "published_posts" | "failed_jobs" | "awaiting_approval" | "total_jobs",
    number
  >;
  posts_by_status: Record<PostStatus, number>;
  jobs_by_status: Record<JobStatus, number>;
  publish_trend: { date: string; facebook: number; instagram: number }[];
  upcoming: Post[];
  recent_jobs: Job[];
}

export const TONES: Tone[] = ["friendly", "professional", "playful", "inspirational", "bold", "informative"];
export const PLATFORMS: Platform[] = ["instagram", "facebook"];
