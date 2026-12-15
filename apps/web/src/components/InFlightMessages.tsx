import { useChatStore } from "../features/chat/store";
import MessageBubble from "./MessageBubble";
import TypingIndicator from "./TypingIndicator";

export default function InFlightMessages({ threadId }: { threadId?: string }) {
  const inFlight = useChatStore((s) => s.inFlight);
  if (!inFlight || (threadId && inFlight.threadId !== threadId)) return null;
  return (
    <>
      {inFlight.userContent && (
        <MessageBubble author="user" content={inFlight.userContent} timestamp={inFlight.createdAt} />
      )}
      {inFlight.text ? (
        <MessageBubble author="assistant" content={inFlight.text} />
      ) : (
        <TypingIndicator />
      )}
    </>
  );
}
