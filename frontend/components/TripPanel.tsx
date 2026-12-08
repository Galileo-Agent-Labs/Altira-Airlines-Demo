import { airportName, arrivalLocal, flightMinutes, tripExtras } from "@/lib/airports";
import {
  addMinutes,
  CABIN_LABEL,
  CAUSE_LABEL,
  formatDate,
  formatDuration,
  formatTime,
  type Trip,
} from "@/lib/api";
import { AlertIcon, ChatIcon, CheckIcon, ChevronIcon, PlaneIcon } from "./Icons";

function Banner({ trip, onChat }: { trip: Trip; onChat: () => void }) {
  if (trip.status === "rebooked") {
    return (
      <div className="flex items-start gap-3 border-b border-emerald-200 bg-emerald-50 px-7 py-4 text-emerald-900">
        <CheckIcon className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
        <div>
          <div className="font-semibold">You&apos;re rebooked on {trip.flight}</div>
          <div className="text-sm text-emerald-900/80">
            Departs {formatTime(trip.departure_local)}, {formatDate(trip.departure_local)}. Your checked bags moved with you, and there's no charge for the change.
          </div>
        </div>
      </div>
    );
  }
  if (trip.status === "refunded") {
    return (
      <div className="flex items-start gap-3 border-b border-navy-100 bg-navy-50 px-7 py-4 text-navy-900">
        <CheckIcon className="mt-0.5 h-5 w-5 shrink-0 text-navy-700" />
        <div>
          <div className="font-semibold">Trip cancelled and refunded</div>
          <div className="text-sm text-navy-800/80">
            ${trip.fare_usd?.toFixed(2)} is on its way to your original form of payment (5 to 7 business days).
          </div>
        </div>
      </div>
    );
  }
  if (trip.status === "cancelled") {
    return (
      <div className="flex items-start justify-between gap-3 border-b border-rose-200 bg-rose-50 px-7 py-4 text-rose-900">
        <div className="flex gap-3">
          <AlertIcon className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div>
            <div className="font-semibold">Your flight {trip.flight} has been cancelled</div>
            <div className="text-sm text-rose-900/80">We&apos;re sorry. We can move you to another flight or refund your ticket.</div>
          </div>
        </div>
        <BannerButton onClick={onChat} />
      </div>
    );
  }
  if (trip.status === "delayed" && trip.delay_minutes > 0) {
    const newDep = addMinutes(trip.departure_local, trip.delay_minutes);
    const cause = CAUSE_LABEL[trip.disruption_cause]?.toLowerCase() ?? "operational reasons";
    return (
      <div className="flex items-start justify-between gap-3 border-b border-amber-200 bg-amber-50 px-7 py-4 text-amber-950">
        <div className="flex gap-3">
          <AlertIcon className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <div className="font-semibold">Your flight is delayed about {Math.round(trip.delay_minutes / 30) / 2} hours</div>
            <div className="text-sm text-amber-950/80">
              {trip.flight} now departs at {formatTime(newDep)} instead of {formatTime(trip.departure_local)}, due to {cause}.
              You can change to another flight at no cost.
            </div>
          </div>
        </div>
        <BannerButton onClick={onChat} />
      </div>
    );
  }
  return (
    <div className="flex items-center gap-3 border-b border-emerald-200 bg-emerald-50 px-7 py-3 text-sm font-semibold text-emerald-900">
      <CheckIcon className="h-5 w-5 text-emerald-600" /> On time
    </div>
  );
}

function BannerButton({ onClick }: { onClick: () => void }) {
  return (
    <button onClick={onClick} className="flex shrink-0 items-center gap-2 rounded-full bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800">
      <ChatIcon className="h-4 w-4" /> See my options
    </button>
  );
}

function Time({ label, actual, planned, code, city }: { label: string; actual: string; planned?: string; code: string; city: string }) {
  const changed = planned && planned !== actual;
  return (
    <div className="min-w-[170px]">
      <div className="text-xs font-semibold tracking-wide text-navy-700/70 uppercase">{label}</div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className={`text-[34px] leading-none font-semibold ${changed ? "text-amber-700" : "text-navy-950"}`}>{formatTime(actual)}</span>
        {changed && <span className="text-sm text-navy-700/60 line-through">{formatTime(planned!)}</span>}
      </div>
      <div className="mt-2 text-lg font-semibold text-navy-900">{code}</div>
      <div className="text-sm text-navy-700">{city}</div>
      <div className="text-xs text-navy-700/70">{airportName(code)}</div>
    </div>
  );
}

function Detail({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div>
      <div className="text-xs font-semibold tracking-wide text-navy-700/70 uppercase">{label}</div>
      <div className="mt-1 text-[15px] font-semibold text-navy-950">{value}</div>
      {sub && <div className="text-xs text-navy-700">{sub}</div>}
    </div>
  );
}

export function TripPanel({ trip, originalDeparture, onChat }: { trip: Trip; originalDeparture: string; onChat: () => void }) {
  const extras = tripExtras(trip.confirmation_code, trip.flight);
  const delayed = trip.status === "delayed" ? trip.delay_minutes : 0;
  const depart = addMinutes(trip.departure_local, delayed);
  const arrive = arrivalLocal(trip.origin, trip.destination, depart);
  const plannedArrive = arrivalLocal(trip.origin, trip.destination, originalDeparture);
  const minutes = flightMinutes(trip.origin, trip.destination);
  const inactive = trip.status === "refunded" || trip.status === "cancelled";

  return (
    <section className="overflow-hidden rounded-2xl border border-navy-100 bg-white shadow-[0_8px_30px_rgba(11,31,58,0.06)]">
      <div className="flex items-center justify-between bg-navy-900 px-7 py-4 text-white">
        <div>
          <div className="text-xl font-semibold">
            {trip.origin_city} to {trip.destination_city}
          </div>
          <div className="text-sm text-navy-100/80">
            {formatDate(depart, "long")} · One way · 1 traveler
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs tracking-wide text-navy-100/70 uppercase">Confirmation</div>
          <div className="font-mono text-lg font-semibold tracking-widest text-gold-400">{trip.confirmation_code}</div>
        </div>
      </div>

      <Banner trip={trip} onChat={onChat} />

      <div className={`px-7 pt-6 pb-5 ${inactive ? "opacity-50" : ""}`}>
        <div className="flex items-center justify-between gap-6">
          <Time label="Departs" actual={depart} planned={originalDeparture} code={trip.origin} city={trip.origin_city} />
          <div className="flex flex-1 flex-col items-center px-2">
            <div className="text-xs text-navy-700">{minutes ? formatDuration(minutes) : ""} · Nonstop</div>
            <div className="relative my-2 flex w-full items-center">
              <span className="h-2 w-2 rounded-full border-2 border-navy-700" />
              <span className="h-px flex-1 border-t-2 border-dashed border-navy-100" />
              <PlaneIcon className="mx-1 h-5 w-5 rotate-90 text-navy-900" />
              <span className="h-px flex-1 border-t-2 border-dashed border-navy-100" />
              <span className="h-2 w-2 rounded-full bg-navy-700" />
            </div>
            <div className="text-sm font-semibold text-navy-900">
              {trip.flight}
              {trip.rebooked_from && <span className="font-normal text-navy-700"> · was {trip.rebooked_from}</span>}
            </div>
            <div className="text-xs text-navy-700">{extras.aircraft}</div>
          </div>
          {arrive && (
            <div className="text-right">
              <Time label="Arrives" actual={arrive} planned={plannedArrive ?? undefined} code={trip.destination} city={trip.destination_city} />
            </div>
          )}
        </div>
      </div>

      <div className={`grid grid-cols-4 gap-x-6 gap-y-5 border-t border-navy-100 px-7 py-5 ${inactive ? "opacity-50" : ""}`}>
        <Detail label="Traveler" value={trip.traveler} sub={`Altira Club ${trip.loyalty_tier}`} />
        <Detail label="Cabin" value={CABIN_LABEL[trip.cabin] ?? trip.cabin} sub={`Seat ${extras.seat}`} />
        <Detail label="Gate" value={extras.gate} sub={`Terminal ${extras.terminal}`} />
        <Detail label="Boarding" value={formatTime(addMinutes(depart, -40))} sub="Group 2" />
        <Detail label="Bags" value="1 checked" sub="Carry-on included" />
        <Detail label="Status" value={statusLabel(trip)} sub={trip.disruption_cause !== "none" ? CAUSE_LABEL[trip.disruption_cause] : undefined} />
        <Detail label="Meals" value="Snacks for purchase" />
        <Detail label="Wi-Fi" value="Available" />
      </div>

      <div className="flex gap-3 border-t border-navy-100 bg-navy-50/60 px-7 py-4">
        {["Change flight", "Upgrade", "Seats", "Bags", "Check in"].map((a, i) => (
          <span
            key={a}
            className={`flex items-center gap-1 rounded-full px-4 py-2 text-sm font-semibold ${i === 4 ? "bg-gold-500 text-navy-950" : "border border-navy-100 bg-white text-navy-900"}`}
          >
            {a}
            {i < 4 && <ChevronIcon className="h-3.5 w-3.5 text-navy-700" />}
          </span>
        ))}
      </div>
    </section>
  );
}

function statusLabel(trip: Trip): string {
  if (trip.status === "delayed") return "Delayed";
  if (trip.status === "rebooked") return "Rebooked";
  if (trip.status === "refunded") return "Refunded";
  if (trip.status === "cancelled") return "Cancelled";
  return "On time";
}
