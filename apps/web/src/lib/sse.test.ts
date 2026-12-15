import { describe, expect, it } from "vitest";
import { parseSseEvents } from "./sse";

describe("parseSseEvents", () => {
  it("parses token and done frames", () => {
    const result = parseSseEvents(
      'data: {"type":"token","content":"Olá"}\n\n' +
        'data: {"type":"done","message_id":"m1","thread_id":"t1"}\n\n',
    );
    expect(result.events).toEqual([
      { type: "token", content: "Olá" },
      { type: "done", message_id: "m1", thread_id: "t1" },
    ]);
    expect(result.rest).toBe("");
  });

  it("keeps an incomplete trailing frame in rest", () => {
    const result = parseSseEvents(
      'data: {"type":"token","content":"A"}\n\ndata: {"type":"token","content":"B"}',
    );
    expect(result.events).toHaveLength(1);
    expect(result.rest).toBe('data: {"type":"token","content":"B"}');
  });

  it("skips malformed and unknown frames", () => {
    const result = parseSseEvents(
      "data: not-json\n\ndata: {\"type\":\"other\"}\n\n",
    );
    expect(result.events).toEqual([]);
  });
});
