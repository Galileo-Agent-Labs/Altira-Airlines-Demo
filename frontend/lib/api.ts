export const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";

export type Trip = {
  confirmation_code: string;
  traveler: string;
  first_name: string;
  loyalty_tier: string;
  member_years?: number | null;
  flight: string;
  date: string;
  origin: string;
  destination: string;
  origin_city: string;
  destination_city: string;
  departure_local: string;
  status: string;
  delay_minutes: number;
  disruption_cause: string;
  cabin: string;
  fare_usd?: number | null;
  rebooked_from?: string | null;
};

export type VoucherCardData = {
  kind: "voucher";
  voucher_id: string;
  amount_usd: number;
  type: "meal" | "travel_credit";
  confirmation_code: string;
};

export type RefundCardData = {
  kind: "refund";
  refund_id: string;
  confirmation_code: string;
  amount_usd: number;
  to: string;
  processing: string;
};

export type RebookCardData = {
  kind: "rebook";
  flight: string;
  origin: string;
  destination: string;
  origin_city: string;
  destination_city: string;
  depart_local: string;
  cabin: string;
};

export type FlightOption = { flight: string; depart_local: string; seats_left: number };

export type OptionsCardData = {
  kind: "options";
  origin: string;
  destination: string;
  flights: FlightOption[];
  current: { flight: string; depart_local: string } | null;
  refund_usd: number | null;
};

export type CallbackCardData = { kind: "callback"; ticket_id: string; eta: string };

export type Card = VoucherCardData | RefundCardData | RebookCardData | OptionsCardData | CallbackCardData;

export type ChatEvent =
  | { type: "session"; chat_id: string }
  | { type: "status"; tool: string; text: string }
  | { type: "trip"; trip: Trip }
  | { type: "delta"; text: string }
  | { type: "card"; card: Card }
  | { type: "error"; message: string }
  | { type: "done"; outcome: string; session_id: string | null; trace_url: string | null; guardrail: string | null };

export type Scenario = { id: string; label: string; booking: string; lines: number };

export async function streamChat(
  body: { message: string; chat_id: string | null; scenario_id: string },
  onEvent: (e: ChatEvent) => void,
): Promise<void> {
  const resp = await fetch(`${BACKEND_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok || !resp.body) throw new Error(`chat failed: ${resp.status}`);
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const data = block
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trimStart())
        .join("\n");
      if (data) onEvent(JSON.parse(data) as ChatEvent);
    }
  }
}

export async function nextLine(scenarioId: string, chatId: string | null) {
  const params = new URLSearchParams({ scenario_id: scenarioId });
  if (chatId) params.set("chat_id", chatId);
  const resp = await fetch(`${BACKEND_URL}/replay/next?${params}`);
  if (!resp.ok) return null;
  return (await resp.json()) as { line: string | null; done: boolean; index: number; total: number };
}

export async function resetChat(chatId: string) {
  await fetch(`${BACKEND_URL}/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId }),
  });
}

export async function fetchTrip(code: string): Promise<Trip | null> {
  try {
    const resp = await fetch(`${BACKEND_URL}/trip/${encodeURIComponent(code)}`);
    return resp.ok ? ((await resp.json()) as Trip) : null;
  } catch {
    return null;
  }
}

export async function listScenarios(): Promise<Scenario[]> {
  try {
    const resp = await fetch(`${BACKEND_URL}/scenarios`);
    return ((await resp.json()) as { scenarios: Scenario[] }).scenarios;
  } catch {
    return [];
  }
}

export type PresenterTab = { id: string; label: string; scenes: string; url: string };

export type PresenterState = {
  ids: { project: string; project_id: string; log_stream_id: string; console: string };
  tabs: PresenterTab[];
  checks: {
    guardrails?: { name: string; enabled: boolean }[] | { error: string };
    live_feedback?: number | { error: string };
    ratings?: Record<string, string[]> | { error: string };
    evaluator?: { versions: number; staged: boolean } | { error: string };
    signal_evaluators?: string[] | { error: string };
  };
};

export type ResetStep = { step: string; ok: boolean; detail: string };

/** Tells the app's tab to clear its chat when the presenter page resets the demo. */
export const PRESENTER_CHANNEL = "altira-presenter";

export async function presenterState(refresh = false): Promise<PresenterState> {
  const resp = await fetch(`${BACKEND_URL}/presenter/state${refresh ? "?refresh=true" : ""}`);
  if (!resp.ok) throw new Error((await resp.text()) || `state failed: ${resp.status}`);
  return (await resp.json()) as PresenterState;
}

export async function presenterReset(): Promise<{ ok: boolean; steps: ResetStep[] }> {
  const resp = await fetch(`${BACKEND_URL}/presenter/reset`, { method: "POST" });
  if (!resp.ok) throw new Error((await resp.text()) || `reset failed: ${resp.status}`);
  return (await resp.json()) as { ok: boolean; steps: ResetStep[] };
}

/** "2026-12-04 15:00" plus minutes, as the same "YYYY-MM-DD HH:MM" local format. */
export function addMinutes(local: string, minutes: number): string {
  const [d, t = "00:00"] = local.split(" ");
  const [y, mo, da] = d.split("-").map(Number);
  const [h, mi] = t.split(":").map(Number);
  const dt = new Date(Date.UTC(y, mo - 1, da, h, mi + minutes));
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())} ${pad(dt.getUTCHours())}:${pad(dt.getUTCMinutes())}`;
}

export function formatTime(local: string): string {
  const time = local.split(" ")[1] ?? local;
  const [h, m] = time.split(":").map(Number);
  if (Number.isNaN(h)) return local;
  const suffix = h >= 12 ? "PM" : "AM";
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${suffix}`;
}

export function formatDate(local: string, style: "short" | "long" = "short"): string {
  const d = new Date(`${local.split(" ")[0]}T12:00:00`);
  if (Number.isNaN(d.getTime())) return local;
  return d.toLocaleDateString("en-US", style === "long"
    ? { weekday: "long", month: "long", day: "numeric", year: "numeric" }
    : { weekday: "short", month: "short", day: "numeric" });
}

export function formatDuration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`;
}

export const CAUSE_LABEL: Record<string, string> = {
  weather: "Weather",
  atc: "Air traffic control",
  mechanical: "Mechanical issue",
  crew: "Crew availability",
  altira_cancellation: "Cancelled by Altira",
  none: "None",
};

export const VOUCHER_LABEL: Record<string, string> = {
  meal: "Meal voucher",
  travel_credit: "Travel credit",
};

export const CABIN_LABEL: Record<string, string> = {
  economy: "Economy",
  premium_economy: "Premium Economy",
  business: "Business",
  first: "First",
};
