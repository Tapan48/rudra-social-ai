import type { Business, Dashboard, Job, Page, Post, PostDetail, User } from "./types";

// Empty = same origin: Next.js proxies /api/* to the backend (see next.config.ts), so the app is
// served from one public URL. Set NEXT_PUBLIC_API_URL to call the API directly (local dev, Docker).
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "rudra_token";
const USER_KEY = "rudra_user";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

export const session = {
  token: () => (typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)),
  user: (): User | null => {
    if (typeof window === "undefined") return null;
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  },
  set: (token: string, user: User) => {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  },
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  },
};

async function request<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = session.token();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.json !== undefined) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${API_URL}/api${path}`, {
      ...init,
      headers,
      body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Cannot reach the server. Check your connection and try again.");
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error ?? {};
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/login")) {
      session.clear();
      // Outside React: hard redirect to the login page on an expired session.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = "/login";
    }
    throw new ApiError(res.status, err.code ?? "HTTP_ERROR", err.message ?? res.statusText, err.details);
  }
  return data as T;
}

const qs = (params: Record<string, string | number | string[] | undefined | null>) => {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
};

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/auth/login", { method: "POST", json: { email, password } }),
  me: () => request<User>("/auth/me"),

  businesses: () => request<Business[]>("/businesses"),
  createBusiness: (body: Partial<Business>) => request<Business>("/businesses", { method: "POST", json: body }),
  updateBusiness: (id: string, body: Partial<Business>) =>
    request<Business>(`/businesses/${id}`, { method: "PATCH", json: body }),

  posts: (params: { status?: string[]; business_id?: string; platform?: string; q?: string; page?: number }) =>
    request<Page<Post>>(`/posts${qs({ ...params, page_size: 20 })}`),
  post: (id: string) => request<PostDetail>(`/posts/${id}`),
  generate: (body: {
    business_id: string;
    topic: string;
    audience: string;
    tone: string;
    platforms: string[];
    extra_instructions?: string;
  }) => request<PostDetail>("/posts/generate", { method: "POST", json: body }),
  regenerate: (id: string, instruction?: string) =>
    request<PostDetail>(`/posts/${id}/regenerate`, { method: "POST", json: { instruction: instruction || null } }),
  edit: (id: string, body: { title?: string; caption: string; hashtags: string[]; cta: string; platforms?: string[] }) =>
    request<PostDetail>(`/posts/${id}`, { method: "PATCH", json: body }),
  submit: (id: string) => request<PostDetail>(`/posts/${id}/submit`, { method: "POST", json: {} }),
  approve: (id: string, comment?: string) =>
    request<PostDetail>(`/posts/${id}/approve`, { method: "POST", json: { comment: comment || null } }),
  reject: (id: string, comment: string) =>
    request<PostDetail>(`/posts/${id}/reject`, { method: "POST", json: { comment } }),
  publish: (id: string, body: { mode: "now" | "schedule"; scheduled_at?: string; platforms?: string[] }) =>
    request<PostDetail>(`/posts/${id}/publish`, { method: "POST", json: body }),
  cancelSchedule: (id: string) => request<PostDetail>(`/posts/${id}/cancel-schedule`, { method: "POST" }),
  simulateFailure: (id: string, enabled: boolean) =>
    request<PostDetail>(`/posts/${id}/simulate-failure`, { method: "PUT", json: { enabled } }),

  jobs: (params: { status?: string[]; platform?: string; post_id?: string; page?: number }) =>
    request<Page<Job>>(`/jobs${qs({ ...params, page_size: 25 })}`),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  retryJob: (id: string) => request<Job>(`/jobs/${id}/retry`, { method: "POST" }),

  dashboard: () => request<Dashboard>("/dashboard/stats"),
  health: () => request<{ status: string; db: string; queue_backend: string; ai_configured: boolean }>("/health"),
};
