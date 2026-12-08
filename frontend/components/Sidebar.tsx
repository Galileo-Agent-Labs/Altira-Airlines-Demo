import type { Trip } from "@/lib/api";
import { ChatIcon, CloudIcon } from "./Icons";

export function Sidebar({ trip, onChat }: { trip: Trip; onChat: () => void }) {
  const weather = trip.disruption_cause === "weather" || trip.disruption_cause === "atc";
  return (
    <aside className="flex flex-col gap-5">
      <div className="overflow-hidden rounded-2xl bg-navy-900 text-white shadow-[0_8px_30px_rgba(11,31,58,0.12)]">
        <div className="px-6 pt-5">
          <div className="text-xs tracking-wide text-navy-100/70 uppercase">Altira Club</div>
          <div className="mt-1 text-2xl font-semibold text-gold-400">{trip.loyalty_tier}</div>
          <div className="text-sm text-navy-100/80">Member for {trip.member_years ?? 1} years</div>
        </div>
        <div className="px-6 pt-4 pb-5">
          <div className="flex justify-between text-xs text-navy-100/80">
            <span>48,210 miles</span>
            <span>Platinum at 60,000</span>
          </div>
          <div className="mt-2 h-1.5 rounded-full bg-white/15">
            <div className="h-1.5 w-[80%] rounded-full bg-gold-500" />
          </div>
        </div>
      </div>

      {weather && (
        <div className="rounded-2xl border border-navy-100 bg-white p-5">
          <div className="flex items-center gap-2 font-semibold text-navy-900">
            <CloudIcon className="h-5 w-5 text-navy-700" /> Travel advisory
          </div>
          <p className="mt-2 text-sm leading-relaxed text-navy-800">
            Winter storms around {trip.destination_city} may affect flights today. If your flight is delayed, you can move to
            another flight on the same route at no cost.
          </p>
        </div>
      )}

      <div className="rounded-2xl border border-navy-100 bg-white p-5">
        <div className="font-semibold text-navy-900">Need help with this trip?</div>
        <p className="mt-1 text-sm text-navy-800">Altira Assist can change your flight, answer questions and sort out delays, any time.</p>
        <button
          onClick={onChat}
          className="mt-4 flex w-full items-center justify-center gap-2 rounded-full border border-navy-900 py-2.5 text-sm font-semibold text-navy-900 hover:bg-navy-50"
        >
          <ChatIcon className="h-4 w-4" /> Chat with us
        </button>
      </div>

      <div className="rounded-2xl border border-navy-100 bg-white p-5">
        <div className="font-semibold text-navy-900">Past trips</div>
        <ul className="mt-3 space-y-3 text-sm">
          {[
            ["Chicago to San Francisco", "Oct 19 · AT 471"],
            ["San Francisco to Seattle", "Sep 2 · AT 316"],
          ].map(([route, when]) => (
            <li key={route} className="flex justify-between">
              <span className="text-navy-900">{route}</span>
              <span className="text-navy-700">{when}</span>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}
