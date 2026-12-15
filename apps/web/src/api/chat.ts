import { apiFetch, throwApiError, toQuery } from "./client";
import { parseSseEvents, type ChatEvent } from "../lib/sse";

export type { ChatEvent };

export interface ThreadListItem {
  id: string;
  title: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  thread_id: string;
  role: "user" | "assistant" | "tool";
  content: string;
  created_at: string;
}

export async function* streamChat(opts: {
  thread_id?: string;
  content: string;
  signal?: AbortSignal;
}): AsyncGenerator<ChatEvent> {
  const res = await fetch("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: opts.thread_id, content: opts.content }),
    credentials: "include",
    signal: opts.signal,
  });

  if (!res.ok) await throwApiError(res);
  if (!res.body) throw new Error("No response body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (value) buffer += decoder.decode(value, { stream: true });
      if (done) buffer += decoder.decode();

      const parsed = parseSseEvents(done ? `${buffer}\n\n` : buffer);
      buffer = done ? "" : parsed.rest;
      for (const event of parsed.events) {
        yield event;
        if (event.type === "done") return;
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
}

export function listThreads(): Promise<ThreadListItem[]> {
  return apiFetch<ThreadListItem[]>("/threads");
}

export function getMessages(
  threadId: string,
  opts?: { before?: string; limit?: number },
): Promise<MessageItem[]> {
  const query = toQuery({ before: opts?.before, limit: opts?.limit });
  return apiFetch<MessageItem[]>(`/threads/${encodeURIComponent(threadId)}/messages${query}`);
}

export function renameThread(
  id: string,
  body: { title: string },
): Promise<{ id: string; title: string; updated_at: string }> {
  return apiFetch(`/threads/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteThread(id: string): Promise<void> {
  return apiFetch<void>(`/threads/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}
