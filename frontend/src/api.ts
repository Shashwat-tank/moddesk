// Typed client for the ModDesk API.

export type Label = "clean" | "offensive" | "hate";
export type Status = "published" | "in_review" | "removed" | "auto_removed";

export interface Term { term: string; weight: number }
export interface Decision {
  id: number; moderator: string; action: "approve" | "remove"; label: Label;
  note: string; model_label: Label; created_at: string;
}
export interface Post {
  id: number; author: string; text: string; status: Status; predicted_label: Label;
  harm_score: number; probabilities: Record<Label, number>; model_version: string; created_at: string;
}
export interface PostDetail extends Post {
  explanation: Term[]; decisions: Decision[]; review_state: string | null;
}
export interface QueueItem {
  item_id: number; priority: number; enqueued_at: string; claimed_until: string; post: PostDetail;
}
export interface Thresholds { auto_remove: number; review: number }
export interface Scores {
  label: Label; harm: number; probabilities: Record<Label, number>;
  action: "publish" | "review" | "auto_remove"; model_version: string; explanation: Term[];
}
export interface ModelVersion {
  version: string; status: string; metrics: ModelMetrics; thresholds: Thresholds;
  note: string; created_at: string; activated_at: string | null;
}
export interface ModelMetrics {
  accuracy?: number; macro_f1?: number; harmful_roc_auc?: number; train_size?: number;
  extra_labels?: number; train_seconds?: number;
  per_class?: Record<Label, { precision: number; recall: number; f1: number; support: number }>;
  confusion_matrix?: { labels: Label[]; matrix: number[][] };
  policy?: {
    assumed_harmful_rate: number; auto_removed_share: number; review_share: number;
    published_share: number; auto_remove_precision: number | null; harmful_recall: number;
  };
  model_selection?: { param: string; val_macro_f1: Record<string, number>; chosen: number };
}
export interface Overview {
  window_hours: number;
  posts_by_status: Record<Status, number>;
  volume: { hour: string; published: number; in_review: number; removed: number; auto_removed: number }[];
  decisions: number; moderator_agreement: number | null;
  model_vs_moderator: { labels: Label[]; matrix: number[][] };
  appeals_restored: number; auto_removed_in_window: number; median_review_seconds: number | null;
  decisions_by_moderator: Record<string, number>;
  active_model: { version: string; macro_f1: number; thresholds: Thresholds };
}
export interface QueueStats { pending: number; claimed: number; done: number; oldest_waiting_seconds: number }
export interface AuditEntry {
  id: number; actor: string; action: string; post_id: number | null;
  detail: Record<string, unknown>; created_at: string;
}
export interface Me { username: string; role: "admin" | "moderator"; token?: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

const TOKEN_KEY = "moddesk.token";
export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401 && path !== "/api/auth/login") {
    tokenStore.clear();
    window.dispatchEvent(new Event("moddesk:signed-out"));
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (username: string, password: string) => request<Me>("POST", "/api/auth/login", { username, password }),
  me: () => request<Me>("GET", "/api/auth/me"),
  claimNext: (skip: number[] = []) => request<QueueItem | null>("POST", "/api/queue/next", { skip }),
  release: (itemId: number) => request<{ ok: boolean }>("POST", `/api/queue/${itemId}/release`),
  decideItem: (itemId: number, action: "approve" | "remove", label: Label, note = "") =>
    request<{ status: Status }>("POST", `/api/queue/${itemId}/decide`, { action, label, note }),
  decidePost: (postId: number, action: "approve" | "remove", label: Label, note = "") =>
    request<{ status: Status }>("POST", `/api/posts/${postId}/decide`, { action, label, note }),
  queueStats: () => request<QueueStats>("GET", "/api/queue/stats"),
  posts: (params: { status?: string; q?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== "") qs.set(k, String(v)); });
    return request<{ total: number; items: Post[] }>("GET", `/api/posts?${qs}`);
  },
  post: (id: number) => request<PostDetail>("GET", `/api/posts/${id}`),
  classify: (text: string) => request<Scores>("POST", "/api/classify", { text }),
  overview: (hours: number) => request<Overview>("GET", `/api/metrics/overview?hours=${hours}`),
  models: () => request<ModelVersion[]>("GET", "/api/models"),
  modelStatus: () => request<{ training: boolean; moderator_labels: number; active_version: string; thresholds: Thresholds }>("GET", "/api/models/status"),
  retrain: () => request<{ version: string }>("POST", "/api/models/retrain"),
  activate: (version: string) => request<ModelVersion>("POST", `/api/models/${version}/activate`),
  auditForPost: (postId: number) => request<AuditEntry[]>("GET", `/api/audit?post_id=${postId}`),
  audit: (beforeId?: number) => request<AuditEntry[]>("GET", `/api/audit?limit=50${beforeId ? `&before_id=${beforeId}` : ""}`),
};
