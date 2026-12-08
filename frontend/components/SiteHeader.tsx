import { SearchIcon } from "./Icons";

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <circle cx="16" cy="16" r="16" className="fill-navy-900" />
        <path d="M8 22 16 8l8 14h-3.4L16 13.6 11.4 22H8Z" className="fill-gold-500" />
        <path d="M12.6 19.2h6.8" className="stroke-white" strokeWidth="1.6" />
      </svg>
      <span className={`text-[21px] font-semibold tracking-tight ${light ? "text-white" : "text-navy-900"}`}>
        Altira<span className="font-light text-gold-500"> Air</span>
      </span>
    </div>
  );
}

const NAV = ["Book", "My trips", "Travel info", "Altira Club", "Deals"];

export function SiteHeader({ name, tier }: { name: string; tier: string }) {
  const initials = name.split(" ").map((p) => p[0]).join("").slice(0, 2);
  return (
    <header className="shadow-[0_1px_0_rgba(11,31,58,0.08)]">
      <div className="bg-navy-950 text-[12px] text-navy-100/80">
        <div className="mx-auto flex h-8 max-w-[1280px] items-center justify-between px-8">
          <div className="flex gap-5">
            <span>Flight status</span>
            <span>Check in</span>
            <span>Help center</span>
          </div>
          <div className="flex gap-5">
            <span>United States · English</span>
            <span>USD</span>
          </div>
        </div>
      </div>
      <div className="bg-white">
        <div className="mx-auto flex h-[68px] max-w-[1280px] items-center justify-between px-8">
          <div className="flex items-center gap-10">
            <Logo />
            <nav className="flex gap-7 text-[15px] font-medium text-navy-800">
              {NAV.map((item) => (
                <span
                  key={item}
                  className={item === "My trips" ? "relative text-navy-900 after:absolute after:-bottom-[23px] after:left-0 after:h-[3px] after:w-full after:rounded-full after:bg-gold-500" : ""}
                >
                  {item}
                </span>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-5">
            <SearchIcon className="h-5 w-5 text-navy-700" />
            <div className="flex items-center gap-3 rounded-full border border-navy-100 py-1 pr-4 pl-1">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-900 text-xs font-semibold text-white">
                {initials}
              </div>
              <div className="leading-tight">
                <div className="text-[13px] font-semibold text-navy-900">{name}</div>
                <div className="text-[11px] text-navy-700">
                  <span className="font-semibold text-gold-600">{tier}</span> · 48,210 miles
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
