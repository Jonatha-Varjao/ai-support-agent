export type ChatEvent =
  | { type: "token"; content: string }
  | { type: "done"; message_id: string; thread_id: string; cached?: boolean; blocked?: boolean };

function isChatEvent(value: unknown): value is ChatEvent {
  if (typeof value !== "object" || value === null || !("type" in value)) return false;
  if (value.type === "token") {
    return "content" in value && typeof value.content === "string";
  }
  if (value.type === "done") {
    return (
      "message_id" in value &&
      "thread_id" in value &&
      typeof value.message_id === "string" &&
      typeof value.thread_id === "string"
    );
  }
  return false;
}

export function parseSseEvents(buffer: string): { events: ChatEvent[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: ChatEvent[] = [];
  for (const part of parts) {
    const line = part.trim();
    if (!line.startsWith("data: ")) continue;
    try {
      const raw: unknown = JSON.parse(line.slice(6));
      if (isChatEvent(raw)) {
        events.push(raw);
      }
    } catch {
      // skip malformed JSON frames
    }
  }
  return { events, rest };
}
