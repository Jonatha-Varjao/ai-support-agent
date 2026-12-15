import { useEffect, useRef, useCallback } from "react";
import { useParams, Navigate } from "react-router-dom";
import { useChatStore } from "../features/chat/store";
import { useMessages } from "../hooks/useChatThreads";
import { useStreamChat } from "../hooks/useStreamChat";
import { ApiError } from "../api/client";
import MessageBubble from "../components/MessageBubble";
import InFlightMessages from "../components/InFlightMessages";
import ChatInput from "../components/ChatInput";
import Spinner from "../components/Spinner";

export default function ChatPage() {
  const { threadId } = useParams<{ threadId: string }>();
  const { data: serverMessages, isLoading, error, refetch } = useMessages(threadId);
  const inFlight = useChatStore((s) => s.inFlight);
  const clearInFlight = useChatStore((s) => s.clearInFlight);
  const { send, streaming } = useStreamChat({
    threadId,
    onDone: useCallback(async () => {
      await refetch();
      clearInFlight();
    }, [refetch, clearInFlight]),
  });

  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (serverMessages || inFlight?.text) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [serverMessages, inFlight?.text]);

  useEffect(() => {
    return () => {
      clearInFlight();
    };
  }, [clearInFlight]);

  useEffect(() => {
    if (serverMessages && serverMessages.length > 0 && inFlight && !streaming) {
      clearInFlight();
    }
  }, [serverMessages, inFlight, streaming, clearInFlight]);

  const handleSend = useCallback(async (text: string) => {
    if (!threadId) return;
    await send(text);
  }, [threadId, send]);

  if (error instanceof ApiError && error.status === 404) {
    return <Navigate to="/" replace />;
  }

  const messages = serverMessages ?? [];

  return (
    <div className="flex flex-1 flex-col min-h-0">
      <div className="flex-1 overflow-y-auto px-4 py-6 min-h-0">
        <div className="mx-auto max-w-3xl">
          {isLoading && (
            <div className="mt-8 flex justify-center">
              <Spinner size="sm" />
            </div>
          )}
          {!isLoading && messages.length === 0 && (
            <div className="mt-16 text-center text-gray-400 dark:text-gray-500">
              Inicie a conversa enviando uma mensagem
            </div>
          )}
          {messages
            .filter((msg) => msg.role !== "tool")
            .map((msg) => (
              <MessageBubble
                key={msg.id}
                author={msg.role === "user" ? "user" : "assistant"}
                content={msg.content}
                timestamp={msg.created_at}
              />
            ))}
          <InFlightMessages threadId={threadId} />
          <div ref={bottomRef} />
        </div>
      </div>
      <ChatInput onSend={handleSend} disabled={streaming} />
    </div>
  );
}
