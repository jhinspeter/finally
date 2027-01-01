"use client";

import { type FormEvent, memo, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";
import { ChatMessageItem } from "./ChatMessageItem";
import { EmptyState, Panel } from "./Panel";
import { BUTTON, INPUT } from "./styles";

type Status = "loading-history" | "idle" | "sending";

/** `onReply` refreshes the data that the assistant's actions may have changed. */
export const ChatPanel = memo(function ChatPanel({ onReply }: { onReply: () => Promise<void> }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [status, setStatus] = useState<Status>("loading-history");
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .chatHistory()
      .then((history) => !cancelled && setMessages(history))
      .catch(() => !cancelled && setError("Earlier messages couldn't be loaded."))
      .finally(() => !cancelled && setStatus("idle"));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight });
  }, [messages, status, error]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const content = input.trim();
    if (!content || status !== "idle") return;

    const sent: ChatMessage = {
      id: -Date.now(), // replaced by the stored message on the next page load
      role: "user",
      content,
      actions: null,
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, sent]);
    setInput("");
    setError(null);
    setStatus("sending");
    try {
      const reply = await api.sendChat(content);
      setMessages((current) => [...current, reply]);
    } catch (e) {
      // Put the message back in the input so that it can be sent again.
      setMessages((current) => current.filter((message) => message !== sent));
      setInput((current) => current || content);
      setError(errorMessage(e));
    }
    setStatus("idle");
    await onReply();
  }

  return (
    <Panel title="FinAlly assistant" area="chat" testId="chat-panel">
      <div
        ref={scroller}
        aria-live="polite"
        className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-3"
      >
        {status === "idle" && messages.length === 0 && (
          <EmptyState>
            Ask about your portfolio, or say what to trade: “Buy 5 AAPL and watch PYPL”.
          </EmptyState>
        )}
        {messages.map((message) => (
          <ChatMessageItem key={message.id} message={message} />
        ))}
        {status === "sending" && (
          <p data-testid="chat-loading" className="animate-pulse text-muted">
            FinAlly is thinking…
          </p>
        )}
        {error && (
          <p role="alert" className="text-down">
            {error}
          </p>
        )}
      </div>
      <form onSubmit={send} className="flex shrink-0 gap-2 border-t border-line p-2">
        <input
          data-testid="chat-input"
          aria-label="Message to FinAlly"
          placeholder="Message FinAlly"
          autoComplete="off"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          className={`${INPUT} min-w-0 flex-1`}
        />
        <button
          type="submit"
          data-testid="chat-send"
          disabled={status !== "idle" || !input.trim()}
          className={BUTTON}
        >
          Send
        </button>
      </form>
    </Panel>
  );
});
