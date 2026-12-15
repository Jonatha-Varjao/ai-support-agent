import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { STALE_10S, STALE_30S } from "../lib/constants";
import {
  listThreads,
  getMessages,
  renameThread,
  deleteThread,
  type ThreadListItem,
  type MessageItem,
} from "../api/chat";

export function useThreads(enabled = true) {
  return useQuery<ThreadListItem[]>({
    queryKey: ["threads"],
    queryFn: listThreads,
    enabled,
    staleTime: STALE_30S,
  });
}

export function useMessages(threadId: string | undefined, enabled = true) {
  return useQuery<MessageItem[]>({
    queryKey: ["messages", threadId],
    queryFn: () => getMessages(threadId!),
    enabled: enabled && !!threadId,
    staleTime: STALE_10S,
  });
}

export function useRenameThread() {
  const qc = useQueryClient();
  return useMutation<{ id: string; title: string; updated_at: string }, Error, { id: string; title: string }>({
    mutationFn: ({ id, title }) => renameThread(id, { title }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["threads"] });
    },
  });
}

export function useDeleteThread() {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: (id: string) => deleteThread(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["threads"] });
    },
  });
}
