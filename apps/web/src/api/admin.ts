import { apiFetch, toQuery } from "./client";
import type { MessageItem } from "./chat";

export type KBCategory = "product" | "service" | "flow" | "institutional" | "faq";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export interface KBListItem {
  id: string;
  category: KBCategory;
  title: string;
  content: string;
  updated_at: string;
  has_embedding: boolean;
}

export interface KBCreateRequest {
  category?: KBCategory;
  title: string;
  content: string;
}

export interface KBUpdateRequest {
  category?: KBCategory;
  title?: string;
  content?: string;
}

export const KB_CATEGORIES: { value: KBCategory; label: string }[] = [
  { value: "product", label: "Produto" },
  { value: "service", label: "Serviço" },
  { value: "flow", label: "Fluxo interno" },
  { value: "institutional", label: "Informação institucional" },
  { value: "faq", label: "FAQ" },
];

export const KB_CATEGORY_LABELS: Record<KBCategory, string> = {
  product: "Produto",
  service: "Serviço",
  flow: "Fluxo interno",
  institutional: "Informação institucional",
  faq: "FAQ",
};

export function isKBCategory(value: string): value is KBCategory {
  return KB_CATEGORIES.some((category) => category.value === value);
}

export const ADMIN_PAGE_SIZE = 50;

export function listKB(params: { category?: string; page?: number; size?: number } = {}) {
  return apiFetch<Page<KBListItem>>(`/admin/kb${toQuery(params)}`);
}

export function createKB(body: KBCreateRequest) {
  return apiFetch<KBListItem>("/admin/kb", { method: "POST", body: JSON.stringify(body) });
}

export function updateKB(id: string, body: KBUpdateRequest) {
  return apiFetch<KBListItem>(`/admin/kb/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteKB(id: string) {
  return apiFetch<void>(`/admin/kb/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export type UnansweredReason = "no_context" | "injection";

export interface UnansweredListItem {
  id: string;
  thread_id: string;
  message_id: string;
  query: string;
  top_sim: number;
  reason: UnansweredReason;
  resolved: boolean;
  created_at: string;
  user_email: string | null;
  thread_title: string | null;
}

export function listUnanswered(
  params: { reason?: UnansweredReason; resolved?: boolean; page?: number; size?: number } = {},
) {
  return apiFetch<Page<UnansweredListItem>>(`/admin/unanswered${toQuery(params)}`);
}

export function updateUnanswered(id: string, body: { resolved?: boolean }) {
  return apiFetch<UnansweredListItem>(`/admin/unanswered/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export type HandoffStatus = "open" | "contacted" | "closed";

export interface HandoffListItem {
  id: string;
  user_email: string | null;
  thread_id: string;
  thread_title: string | null;
  status: HandoffStatus;
  created_at: string;
}

export interface HandoffUpdateRequest {
  status?: HandoffStatus;
}

export function listHandoffs(params: { status?: string; page?: number; size?: number } = {}) {
  const { status, ...rest } = params;
  return apiFetch<Page<HandoffListItem>>(
    `/admin/handoffs${toQuery({ ...rest, status: status === "all" ? undefined : status })}`,
  );
}

export function updateHandoff(id: string, body: HandoffUpdateRequest) {
  return apiFetch<HandoffListItem>(`/admin/handoffs/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export interface AdminThreadItem {
  id: string;
  title: string;
  user_email: string;
  updated_at: string;
}

export function listAllThreads(params: { user_id?: string; page?: number; size?: number } = {}) {
  return apiFetch<Page<AdminThreadItem>>(`/admin/threads${toQuery(params)}`);
}

export function getAdminMessages(threadId: string, limit?: number) {
  const query = toQuery({ limit });
  return apiFetch<MessageItem[]>(
    `/admin/threads/${encodeURIComponent(threadId)}/messages${query}`,
  );
}
