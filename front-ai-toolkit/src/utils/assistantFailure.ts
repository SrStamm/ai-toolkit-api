import type { Message } from "@/hooks/useChatStream";

/**
 * Mark one assistant message as failed, leaving every other message untouched.
 * Callers pass the complete error text so toasts and message content stay in sync.
 */
export function applyAssistantFailure(
  messages: Message[],
  id: string,
  failureText: string,
): Message[] {
  return messages.map((msg) =>
    msg.id === id
      ? {
          ...msg,
          content: failureText,
          isStreaming: false,
          agentStatus: undefined,
        }
      : msg,
  );
}
