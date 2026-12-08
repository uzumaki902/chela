"use client";

import { useRef, useState } from "react";
import { Brain, Bot, Loader2, Send, User, Wrench } from "lucide-react";
import { ChatStreamEvent, streamChat } from "@/lib/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  memories?: string[];
  toolResults?: string[];
  error?: string;
}

interface ChatPanelProps {
  onCalendarMutated?: () => Promise<void> | void;
}

const MUTATING_TOOLS = new Set([
  "create_event",
  "create_meeting",
  "reschedule_event",
  "reschedule_meeting",
  "update_event",
  "cancel_event",
  "cancel_meeting",
  "delete_event",
]);

export function ChatPanel({ onCalendarMutated }: ChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [statusText, setStatusText] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = input.trim();
    if (!prompt || streaming) return;

    setInput("");
    setStreaming(true);
    setStatusText("Starting turn…");

    const userMsgId = crypto.randomUUID();
    const assistantMsgId = crypto.randomUUID();

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: prompt },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        memories: [],
        toolResults: [],
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    let shouldRefreshCalendar = false;

    const handleEvent = (ev: ChatStreamEvent) => {
      if (ev.conversation_id && typeof ev.conversation_id === "string") {
        setConversationId(ev.conversation_id);
      }

      if (ev.type === "status") {
        setStatusText(typeof ev.message === "string" ? ev.message : "Working…");
        return;
      }

      if (ev.type === "token") {
        const chunk = typeof ev.content === "string" ? ev.content : "";
        if (!chunk) return;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId ? { ...m, content: m.content + chunk } : m
          )
        );
        return;
      }

      if (ev.type === "memory_saved") {
        const memLabel =
          typeof ev.content === "string"
            ? ev.content
            : typeof ev.message === "string"
              ? ev.message
              : "Preference saved";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, memories: [...(m.memories ?? []), memLabel] }
              : m
          )
        );
        return;
      }

      if (ev.type === "tool_result") {
        const toolName = typeof ev.tool === "string" ? ev.tool : "tool";
        if (MUTATING_TOOLS.has(toolName)) {
          shouldRefreshCalendar = true;
        }
        const summary =
          typeof ev.message === "string"
            ? ev.message
            : typeof ev.content === "string"
              ? ev.content
              : `${toolName} completed`;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, toolResults: [...(m.toolResults ?? []), summary] }
              : m
          )
        );
        return;
      }

      if (ev.type === "error") {
        const errMsg =
          typeof ev.message === "string"
            ? ev.message
            : typeof ev.content === "string"
              ? ev.content
              : "Stream error occurred.";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId ? { ...m, error: errMsg } : m
          )
        );
        return;
      }

      if (ev.type === "done") {
        setStatusText(null);
      }
    };

    try {
      await streamChat(
        { message: prompt, conversation_id: conversationId },
        handleEvent,
        controller.signal
      );
      if (shouldRefreshCalendar && onCalendarMutated) {
        await onCalendarMutated();
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        const msg = err instanceof Error ? err.message : "Failed to stream chat.";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId ? { ...m, error: msg } : m
          )
        );
      }
    } finally {
      setStreaming(false);
      setStatusText(null);
      abortRef.current = null;
    }
  };

  const handleNewThread = () => {
    abortRef.current?.abort();
    setConversationId(null);
    setMessages([]);
    setStatusText(null);
    setStreaming(false);
  };

  return (
    <div className="flex h-full flex-col justify-between rounded-2xl border border-zinc-800 bg-zinc-950/90 p-4 text-zinc-100">
      <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-white">Chat with Chela</h2>
          <p className="text-xs text-zinc-400">
            {conversationId ? `Thread: ${conversationId.slice(0, 8)}…` : "New conversation"}
          </p>
        </div>
        <button
          type="button"
          onClick={handleNewThread}
          className="rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs text-zinc-300 hover:bg-zinc-800"
        >
          New Chat
        </button>
      </div>

      <div className="my-3 flex-1 space-y-3 overflow-y-auto pr-1">
        {messages.length === 0 ? (
          <div className="flex h-full items-center justify-center text-center text-xs text-zinc-500">
            Ask Chela to check tomorrow&apos;s schedule, remember a preference, or book a meeting.
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`rounded-xl border p-3 text-sm ${
                m.role === "user"
                  ? "ml-8 border-indigo-500/30 bg-indigo-600/15 text-zinc-100"
                  : "mr-8 border-zinc-800 bg-zinc-900/70 text-zinc-200"
              }`}
            >
              <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium text-zinc-400">
                {m.role === "user" ? (
                  <>
                    <User className="h-3.5 w-3.5 text-indigo-400" />
                    <span>You</span>
                  </>
                ) : (
                  <>
                    <Bot className="h-3.5 w-3.5 text-emerald-400" />
                    <span>Chela</span>
                  </>
                )}
              </div>

              {m.content && (
                <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>
              )}

              {m.toolResults && m.toolResults.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {m.toolResults.map((tr, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-800/90 px-2 py-0.5 text-[11px] text-zinc-300"
                    >
                      <Wrench className="h-3 w-3 text-sky-400" />
                      {tr}
                    </span>
                  ))}
                </div>
              )}

              {m.memories && m.memories.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {m.memories.map((mem, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300"
                    >
                      <Brain className="h-3 w-3" />
                      Saved: {mem}
                    </span>
                  ))}
                </div>
              )}

              {m.error && (
                <p className="mt-2 rounded-md border border-rose-500/30 bg-rose-500/10 p-2 text-xs text-rose-300">
                  {m.error}
                </p>
              )}
            </div>
          ))
        )}

        {statusText && (
          <div className="inline-flex items-center gap-2 rounded-full border border-zinc-800 bg-zinc-900 px-3 py-1 text-xs text-zinc-300">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
            <span>{statusText}</span>
          </div>
        )}
      </div>

      <form onSubmit={(e) => void handleSend(e)} className="flex gap-2 border-t border-zinc-800/80 pt-3">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          placeholder="Message Chela…"
          className="flex-1 rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-sm text-white placeholder:text-zinc-500 focus:border-indigo-500 focus:outline-none disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          <span>Send</span>
        </button>
      </form>
    </div>
  );
}