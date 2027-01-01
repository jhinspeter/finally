import { describeTrade, describeWatchlistChange } from "@/lib/actions";
import type { ChatMessage } from "@/lib/types";

function ActionLine({ status, text }: { status: "executed" | "failed"; text: string }) {
  const failed = status === "failed";
  return (
    <li
      data-testid="chat-action"
      data-status={status}
      className={`flex gap-2 rounded-xs bg-canvas px-2 py-1 ${failed ? "text-down" : ""}`}
    >
      <span aria-hidden className={failed ? "" : "text-up"}>
        {failed ? "✕" : "✓"}
      </span>
      <span className="min-w-0 wrap-anywhere">{text}</span>
    </li>
  );
}

export function ChatMessageItem({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  const actions = [
    ...(message.actions?.trades ?? []).map((a) => ({ ...a, text: describeTrade(a) })),
    ...(message.actions?.watchlist_changes ?? []).map((a) => ({
      ...a,
      text: describeWatchlistChange(a),
    })),
  ];
  return (
    <div
      data-testid={`chat-message-${message.role}`}
      className={isUser ? "ml-8 self-end rounded-md bg-raised px-3 py-2" : undefined}
    >
      <p className="leading-relaxed wrap-anywhere whitespace-pre-wrap">{message.content}</p>
      {actions.length > 0 && (
        <ul className="mt-2 flex flex-col gap-1">
          {actions.map(({ status, text }, index) => (
            <ActionLine key={index} status={status} text={text} />
          ))}
        </ul>
      )}
    </div>
  );
}
