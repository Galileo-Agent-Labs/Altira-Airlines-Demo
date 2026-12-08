"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ChatWidget, type Message } from "@/components/ChatWidget";
import { PresenterMenu } from "@/components/PresenterMenu";
import { Sidebar } from "@/components/Sidebar";
import { SiteHeader } from "@/components/SiteHeader";
import { TripPanel } from "@/components/TripPanel";
import {
  PRESENTER_CHANNEL,
  fetchTrip,
  listScenarios,
  nextLine,
  resetChat,
  streamChat,
  type Scenario,
  type Trip,
} from "@/lib/api";

const TYPE_MS_PER_CHAR = 40;
const DEFAULT_SCENARIO = "hero_jordan";
const DEFAULT_BOOKING = "K7Q2LM";

const uid = () => Math.random().toString(36).slice(2);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function Page() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [baseTrip, setBaseTrip] = useState<Trip | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [typing, setTyping] = useState(false);
  const busyRef = useRef(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [showTraceLinks, setShowTraceLinks] = useState(false);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [scenarioId, setScenarioId] = useState(DEFAULT_SCENARIO);
  const [linesLeft, setLinesLeft] = useState(true);
  const [lineInfo, setLineInfo] = useState("");
  const chatIdRef = useRef<string | null>(null);

  const bookingFor = useCallback(
    (id: string) => scenarios.find((s) => s.id === id)?.booking ?? DEFAULT_BOOKING,
    [scenarios],
  );

  const loadTrip = useCallback(async (code: string) => {
    const t = await fetchTrip(code);
    setTrip(t);
    setBaseTrip(t);
  }, []);

  useEffect(() => {
    listScenarios().then(setScenarios);
    loadTrip(DEFAULT_BOOKING);
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "p") {
        e.preventDefault();
        setMenuOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [loadTrip]);

  const updateAgent = (id: string, fn: (m: Message) => Message) =>
    setMessages((ms) => ms.map((m) => (m.id === id ? fn(m) : m)));

  const send = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      setInput("");
      const agentId = uid();
      setMessages((ms) => [
        ...ms,
        { id: uid(), role: "traveler", text: message, cards: [] },
        { id: agentId, role: "agent", text: "", cards: [], pending: true },
      ]);
      try {
        await streamChat({ message, chat_id: chatIdRef.current, scenario_id: scenarioId }, (e) => {
          if (e.type === "session") chatIdRef.current = e.chat_id;
          else if (e.type === "status") updateAgent(agentId, (m) => ({ ...m, status: e.text }));
          else if (e.type === "trip") setTrip(e.trip);
          else if (e.type === "delta") updateAgent(agentId, (m) => ({ ...m, text: m.text + e.text }));
          else if (e.type === "card") updateAgent(agentId, (m) => ({ ...m, cards: [...m.cards, e.card] }));
          else if (e.type === "done") updateAgent(agentId, (m) => ({ ...m, pending: false, traceUrl: e.trace_url }));
          else if (e.type === "error") console.error(e.message);
        });
      } catch (err) {
        updateAgent(agentId, (m) => ({ ...m, pending: false, text: "Sorry, I couldn't connect just now. Please try again." }));
        console.error(err);
      } finally {
        updateAgent(agentId, (m) => ({ ...m, pending: false }));
        busyRef.current = false;
        setBusy(false);
      }
    },
    [scenarioId],
  );

  const reset = useCallback(
    async (id: string = scenarioId) => {
      if (chatIdRef.current) await resetChat(chatIdRef.current);
      chatIdRef.current = null;
      setMessages([]);
      setInput("");
      setLineInfo("");
      setLinesLeft(id !== "live");
      setChatOpen(false);
      await loadTrip(bookingFor(id));
    },
    [scenarioId, bookingFor, loadTrip],
  );

  const resetRef = useRef(reset);
  resetRef.current = reset;
  useEffect(() => {
    const channel = new BroadcastChannel(PRESENTER_CHANNEL);
    channel.onmessage = (e) => {
      if (e.data?.type !== "reset") return;
      setScenarioId(DEFAULT_SCENARIO);
      resetRef.current(DEFAULT_SCENARIO);
    };
    return () => channel.close();
  }, []);

  const sendNext = useCallback(async () => {
    if (busyRef.current || typing) return;
    setTyping(true);
    try {
      const next = await nextLine(scenarioId, chatIdRef.current);
      if (!next || next.done || !next.line) {
        setLinesLeft(false);
        setLineInfo("No more lines in this scenario.");
        return;
      }
      setLineInfo(`Sent line ${next.index + 1} of ${next.total}`);
      setLinesLeft(next.index + 1 < next.total);
      for (let i = 1; i <= next.line.length; i++) {
        setInput(next.line.slice(0, i));
        await sleep(TYPE_MS_PER_CHAR);
      }
      await sleep(250);
      setTyping(false);
      await send(next.line);
    } finally {
      setTyping(false);
    }
  }, [scenarioId, send, typing]);

  const openChat = () => setChatOpen(true);

  return (
    <div className="min-h-screen bg-navy-50">
      <SiteHeader name={trip?.traveler ?? "Jordan Reyes"} tier={trip?.loyalty_tier ?? "Gold"} />

      <main
        className={`pt-6 pb-16 transition-[padding] duration-300 ${
          chatOpen ? "pr-[544px] pl-12" : "mx-auto max-w-[1280px] px-8"
        }`}
      >
        <div className="text-[13px] text-navy-700">
          Home <span className="mx-1 text-navy-700/50">/</span> <span className="text-navy-900">My trips</span>
        </div>
        <div className="mt-2 flex items-end justify-between">
          <div>
            <h1 className="text-[30px] font-semibold tracking-tight text-navy-950">My trips</h1>
            <p className="text-[15px] text-navy-800">Welcome back, {trip?.first_name ?? "Jordan"}.</p>
          </div>
          <div className="flex gap-1 rounded-full bg-white p-1 text-sm font-semibold shadow-sm">
            <span className="rounded-full bg-navy-900 px-4 py-1.5 text-white">Upcoming (1)</span>
            <span className="px-4 py-1.5 text-navy-800">Past</span>
            <span className="px-4 py-1.5 text-navy-800">Cancelled</span>
          </div>
        </div>

        <div className={`mt-5 grid gap-6 ${chatOpen ? "grid-cols-1" : "grid-cols-[1fr_320px]"}`}>
          {trip && baseTrip ? (
            <TripPanel trip={trip} originalDeparture={baseTrip.departure_local} onChat={openChat} />
          ) : (
            <div className="h-[520px] animate-pulse rounded-2xl bg-white" />
          )}
          {trip && !chatOpen && <Sidebar trip={trip} onChat={openChat} />}
        </div>
      </main>

      <ChatWidget
        open={chatOpen}
        messages={messages}
        input={input}
        busy={busy || typing}
        firstName={trip?.first_name ?? "there"}
        destinationCity={trip?.destination_city ?? "your destination"}
        showTraceLinks={showTraceLinks}
        canSendNext={scenarioId !== "live" && linesLeft}
        onSendNext={sendNext}
        onOpen={openChat}
        onClose={() => setChatOpen(false)}
        onInput={setInput}
        onSend={() => send(input)}
        onChoose={send}
      />

      <PresenterMenu
        open={menuOpen}
        scenarios={scenarios}
        scenarioId={scenarioId}
        showTraceLinks={showTraceLinks}
        lineInfo={lineInfo || "New chat"}
        onClose={() => setMenuOpen(false)}
        onScenario={async (id) => {
          setScenarioId(id);
          await reset(id);
        }}
        onToggleTraceLinks={() => setShowTraceLinks((v) => !v)}
        onReset={() => reset()}
      />
    </div>
  );
}
