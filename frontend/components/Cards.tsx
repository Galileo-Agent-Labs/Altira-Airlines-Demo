import type { ReactNode } from "react";

import {
  CABIN_LABEL,
  formatDate,
  formatTime,
  VOUCHER_LABEL,
  type Card,
  type OptionsCardData,
  type RebookCardData,
  type RefundCardData,
  type VoucherCardData,
} from "@/lib/api";
import { CheckIcon, ChevronIcon, PlaneIcon } from "./Icons";

export function VoucherCard({ card }: { card: VoucherCardData }) {
  return (
    <div className="overflow-hidden rounded-xl border border-gold-400/70 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-gold-100 px-3.5 py-1.5 text-[11px] font-semibold tracking-wide text-navy-900 uppercase">
        <span>{VOUCHER_LABEL[card.type] ?? card.type}</span>
        <span className="font-mono text-navy-700">{card.voucher_id}</span>
      </div>
      <div className="px-3.5 py-2.5">
        <div className="text-2xl font-semibold text-navy-900">${card.amount_usd.toFixed(0)}</div>
        <div className="text-[13px] text-navy-700">Issued to {card.confirmation_code} · added to your Altira wallet</div>
      </div>
    </div>
  );
}

export function RebookCard({ card }: { card: RebookCardData }) {
  return (
    <div className="overflow-hidden rounded-xl border border-navy-100 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-navy-900 px-3.5 py-1.5 text-[11px] font-semibold tracking-wide text-white uppercase">
        <span className="flex items-center gap-1.5">
          <CheckIcon className="h-3.5 w-3.5 text-gold-400" /> You&apos;re rebooked
        </span>
        <span className="text-gold-400">No charge</span>
      </div>
      <div className="px-3.5 py-2.5">
        <div className="flex items-baseline justify-between">
          <span className="flex items-center gap-1.5 text-base font-semibold text-navy-900">
            <PlaneIcon className="h-4 w-4 rotate-90" /> {card.flight}
          </span>
          <span className="text-base font-semibold text-navy-900">{formatTime(card.depart_local)}</span>
        </div>
        <div className="text-[13px] text-navy-700">
          {card.origin} to {card.destination} · {formatDate(card.depart_local)} · {CABIN_LABEL[card.cabin] ?? card.cabin}
        </div>
      </div>
    </div>
  );
}

export function RefundCard({ card }: { card: RefundCardData }) {
  return (
    <div className="overflow-hidden rounded-xl border border-navy-100 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-navy-50 px-3.5 py-1.5 text-[11px] font-semibold tracking-wide text-navy-900 uppercase">
        <span className="flex items-center gap-1.5">
          <CheckIcon className="h-3.5 w-3.5 text-emerald-600" /> Refund confirmed
        </span>
        <span className="font-mono text-navy-700">{card.refund_id}</span>
      </div>
      <div className="px-3.5 py-2.5">
        <div className="text-2xl font-semibold text-navy-900">${card.amount_usd.toFixed(2)}</div>
        <div className="text-[13px] text-navy-700">
          To your {card.to} · {card.processing}
        </div>
      </div>
    </div>
  );
}

function OptionRow(p: {
  title: ReactNode;
  detail: string;
  right: string;
  rightDetail?: string;
  urgent?: boolean;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={p.disabled}
      onClick={p.onClick}
      className="group flex w-full items-center gap-3 px-4 py-3 text-left transition enabled:hover:bg-navy-50 disabled:cursor-default"
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-[15px] font-semibold text-navy-900">{p.title}</div>
        <div className="text-[12.5px] text-navy-700">{p.detail}</div>
      </div>
      <div className="text-right">
        <div className="text-[15px] font-semibold text-navy-900">{p.right}</div>
        {p.rightDetail && (
          <div className={`text-[12px] ${p.urgent ? "font-medium text-amber-700" : "text-navy-700"}`}>{p.rightDetail}</div>
        )}
      </div>
      {!p.disabled && <ChevronIcon className="h-4 w-4 shrink-0 text-navy-700/40 transition group-hover:text-navy-900" />}
    </button>
  );
}

export function OptionsCard(p: { card: OptionsCardData; onChoose?: (text: string) => void }) {
  const { card } = p;
  const disabled = !p.onChoose;
  const choose = (text: string) => p.onChoose?.(text);
  const earliest = [...card.flights].sort((a, b) => a.depart_local.localeCompare(b.depart_local))[0]?.flight;
  return (
    <div className="overflow-hidden rounded-xl border border-navy-100 bg-white shadow-sm">
      <div className="flex items-center justify-between bg-navy-50 px-4 py-2 text-[11px] font-semibold tracking-wide uppercase">
        <span className="text-navy-900">Your options</span>
        <span className="text-emerald-700">Changes are free</span>
      </div>
      <div className="divide-y divide-navy-100">
        {card.flights.map((f) => (
          <OptionRow
            key={f.flight}
            disabled={disabled}
            onClick={() => choose(`I'll take ${f.flight} at ${formatTime(f.depart_local)}, please.`)}
            title={
              <>
                <PlaneIcon className="h-4 w-4 rotate-90 text-navy-700" /> {f.flight}
                {f.flight === earliest && (
                  <span className="rounded-full bg-gold-100 px-2 py-0.5 text-[10.5px] font-semibold tracking-wide text-gold-600 uppercase">
                    Earliest
                  </span>
                )}
              </>
            }
            detail={`${card.origin} to ${card.destination} · ${formatDate(f.depart_local)}`}
            right={formatTime(f.depart_local)}
            rightDetail={`${f.seats_left} seats left`}
            urgent={f.seats_left <= 3}
          />
        ))}
        {card.current && (
          <OptionRow
            disabled={disabled}
            onClick={() => choose(`I'll stay on ${card.current!.flight}.`)}
            title={<>Keep {card.current.flight}</>}
            detail="Stay on your current flight"
            right={formatTime(card.current.depart_local)}
            rightDetail="New time"
          />
        )}
        {card.refund_usd != null && (
          <OptionRow
            disabled={disabled}
            onClick={() => choose("I'd rather not travel. Please refund my ticket.")}
            title="Refund my ticket"
            detail="If you'd rather not travel"
            right={`$${card.refund_usd.toFixed(2)}`}
            rightDetail="To original payment"
          />
        )}
      </div>
    </div>
  );
}

export function ChatCard({ card, onChoose }: { card: Card; onChoose?: (text: string) => void }) {
  if (card.kind === "options") return <OptionsCard card={card} onChoose={onChoose} />;
  if (card.kind === "voucher") return <VoucherCard card={card} />;
  if (card.kind === "rebook") return <RebookCard card={card} />;
  if (card.kind === "refund") return <RefundCard card={card} />;
  return (
    <div className="flex items-center gap-2 rounded-xl border border-navy-100 bg-white px-3.5 py-2.5 text-[13px] text-navy-800 shadow-sm">
      <span className="h-2 w-2 rounded-full bg-gold-500" />
      A specialist will call you {card.eta}
    </div>
  );
}
