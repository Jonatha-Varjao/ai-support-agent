export type ChatEvent =
  | { type: "token"; content: string }
  | { type: "done"; message_id: string; thread_id: string; cached?: boolean; blocked?: boolean };

export function parseSseEvents(buffer: string): { events: ChatEvent[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: ChatEvent[] = [];
  for (const part of parts) {
    const line = part.trim();
    if (!line.startsWith("data: ")) continue;
    try {
      const raw = JSON.parse(line.slice(6));
      if (raw.type === "token" || raw.type === "done") {
        events.push(raw as ChatEvent);
      }
    } catch {
      // skip malformed JSON frames
    }
  }
  return { events, rest };
}
