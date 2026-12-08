"use client";

import { useEffect, useRef } from "react";

import type { Card } from "@/lib/api";
import { ChatCard } from "./Cards";
import { ChatIcon, MinusIcon, SendIcon, SparkIcon } from "./Icons";

export type Message = {
  id: string;
  role: "traveler" | "agent";
  text: string;
  cards: Card[];
  status?: string;
  pending?: boolean;
  traceUrl?: string | null;
};

type Props = {
  open: boolean;
  messages: Message[];
  input: string;
  busy: boolean;
  firstName: string;
  destinationCity: string;
  showTraceLinks: boolean;
  /** Presenter help: a small bubble above the input that types and sends the next scripted line. */
  canSendNext: boolean;
  onSendNext: () => void;
  onOpen: () => void;
  onClose: () => void;
  onInput: (value: string) => void;
  onSend: () => void;
  onChoose: (text: string) => void;
};

const INPUT_MAX_PX = 132;

function Avatar() {
  return (
    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[11px] font-bold text-gold-400">A</div>
  );
}

function Typing({ status }: { status?: string }) {
  return (
    <div className="flex items-center gap-2.5 text-[13px] text-navy-700/80">
      <div className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <span key={i} className="typing-dot h-1.5 w-1.5 rounded-full bg-navy-700" style={{ animationDelay: `${i * 0.15}s` }} />
        ))}
      </div>
      {status && <span>{status}…</span>}
    </div>
  );
}

export function ChatWidget(p: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const lastAgentId = [...p.messages].reverse().find((m) => m.role === "agent")?.id;

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [p.messages, p.open]);

  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, INPUT_MAX_PX)}px`;
    el.scrollTop = el.scrollHeight;
  }, [p.input, p.open]);

  if (!p.open) {
    return (
      <button
        onClick={p.onOpen}
        className="fixed right-8 bottom-8 z-40 flex items-center gap-2.5 rounded-full bg-navy-900 py-3.5 pr-6 pl-5 text-[15px] font-semibold text-white shadow-[0_12px_30px_rgba(11,31,58,0.35)] hover:bg-navy-800"
      >
        <span className="relative">
          <ChatIcon className="h-5 w-5" />
          <span className="absolute -top-0.5 -right-0.5 h-2 w-2 rounded-full bg-gold-500" />
        </span>
        Chat with us
      </button>
    );
  }

  return (
    <section className="chat-pop fixed right-8 bottom-8 z-40 flex h-[min(760px,calc(100vh-120px))] w-[480px] flex-col overflow-hidden rounded-2xl border border-navy-100 bg-white shadow-[0_24px_60px_rgba(11,31,58,0.28)]">
      <header className="flex items-center justify-between bg-navy-900 px-5 py-3.5 text-white">
        <div className="flex items-center gap-3">
          <div className="relative">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gold-500 text-sm font-bold text-navy-950">A</div>
            <span className="absolute right-0 bottom-0 h-2.5 w-2.5 rounded-full border-2 border-navy-900 bg-emerald-400" />
          </div>
          <div className="leading-tight">
            <div className="text-[15px] font-semibold">Altira Assist</div>
            <div className="text-xs text-navy-100/75">Online · replies in seconds</div>
          </div>
        </div>
        <button onClick={p.onClose} className="rounded-full p-1.5 text-navy-100/80 hover:bg-white/10 hover:text-white" aria-label="Minimize chat">
          <MinusIcon />
        </button>
      </header>

      <div ref={scroller} className="flex-1 space-y-5 overflow-y-auto bg-navy-50/50 px-5 pt-5 pb-14">
        <div className="text-center text-[11px] tracking-wide text-navy-700/60 uppercase">Today</div>
        <div className="flex items-start gap-2">
          <Avatar />
          <div className="rounded-2xl rounded-tl-md bg-white px-4 py-3 text-[14.5px] leading-relaxed text-navy-950 shadow-sm">
            Hi {p.firstName}, I&apos;m Altira Assist. I can help with your trip to {p.destinationCity}, rebooking, refunds and more.
            What can I do for you?
          </div>
        </div>

        {p.messages.map((m) =>
          m.role === "traveler" ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[80%] rounded-2xl rounded-br-md bg-navy-900 px-4 py-3 text-[14.5px] leading-relaxed text-white">{m.text}</div>
            </div>
          ) : (
            <div key={m.id} className="flex flex-col gap-2">
              <div className="flex items-start gap-2">
                <Avatar />
                <div className="max-w-[85%] rounded-2xl rounded-tl-md bg-white px-4 py-3 text-[14.5px] leading-relaxed text-navy-950 shadow-sm">
                  {m.text ? m.text : m.pending ? <Typing status={m.status} /> : null}
                </div>
              </div>
              {m.cards.length > 0 && (
                <div className="ml-9 flex flex-col gap-2">
                  {m.cards.map((c, i) => (
                    <ChatCard key={i} card={c} onChoose={m.id === lastAgentId && !p.busy ? p.onChoose : undefined} />
                  ))}
                </div>
              )}
              {p.showTraceLinks && m.traceUrl && !m.pending && (
                <a href={m.traceUrl} target="_blank" rel="noreferrer" className="ml-9 text-[11px] font-medium text-navy-700 underline-offset-2 hover:underline">
                  View trace
                </a>
              )}
            </div>
          ),
        )}
      </div>

      <div className="relative border-t border-navy-100 bg-white px-4 py-3.5">
        {p.canSendNext && !p.busy && (
          <button
            onClick={p.onSendNext}
            aria-label="Suggested reply"
            className="absolute -top-10 right-4 flex h-7 w-7 items-center justify-center rounded-full border border-navy-100 bg-white text-navy-700/50 shadow-sm transition hover:text-gold-600"
          >
            <SparkIcon />
          </button>
        )}
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            p.onSend();
          }}
        >
          <textarea
            ref={field}
            rows={1}
            value={p.input}
            onChange={(e) => p.onInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                p.onSend();
              }
            }}
            placeholder="Type a message"
            className="flex-1 resize-none rounded-[22px] border border-navy-100 bg-navy-50 px-4 py-2.5 text-[14.5px] leading-6 outline-none focus:border-navy-700"
          />
          <button
            type="submit"
            disabled={p.busy || !p.input.trim()}
            className="flex h-[46px] w-[46px] shrink-0 items-center justify-center rounded-full bg-navy-900 text-white transition disabled:opacity-30"
            aria-label="Send"
          >
            <SendIcon />
          </button>
        </form>
      </div>
    </section>
  );
}
