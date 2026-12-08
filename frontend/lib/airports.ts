import { addMinutes } from "./api";

type Airport = { name: string; lat: number; lon: number; utc: number };

// December offsets (standard time). Display only; the back end never needs them.
const AIRPORTS: Record<string, Airport> = {
  SFO: { name: "San Francisco International", lat: 37.62, lon: -122.38, utc: -8 },
  LAX: { name: "Los Angeles International", lat: 33.94, lon: -118.41, utc: -8 },
  SEA: { name: "Seattle-Tacoma International", lat: 47.45, lon: -122.31, utc: -8 },
  PHX: { name: "Phoenix Sky Harbor", lat: 33.43, lon: -112.01, utc: -7 },
  DEN: { name: "Denver International", lat: 39.86, lon: -104.67, utc: -7 },
  ORD: { name: "Chicago O'Hare International", lat: 41.98, lon: -87.9, utc: -6 },
  DFW: { name: "Dallas/Fort Worth International", lat: 32.9, lon: -97.04, utc: -6 },
  AUS: { name: "Austin-Bergstrom International", lat: 30.19, lon: -97.67, utc: -6 },
  ATL: { name: "Atlanta Hartsfield-Jackson", lat: 33.64, lon: -84.43, utc: -5 },
  MIA: { name: "Miami International", lat: 25.79, lon: -80.29, utc: -5 },
  JFK: { name: "New York JFK", lat: 40.64, lon: -73.78, utc: -5 },
  BOS: { name: "Boston Logan International", lat: 42.36, lon: -71.01, utc: -5 },
};

export function airportName(code: string): string {
  return AIRPORTS[code]?.name ?? code;
}

/** Block time in minutes, from great-circle distance, rounded to 5 minutes. */
export function flightMinutes(origin: string, destination: string): number | null {
  const a = AIRPORTS[origin];
  const b = AIRPORTS[destination];
  if (!a || !b) return null;
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  const km = 2 * 6371 * Math.asin(Math.sqrt(h));
  return Math.round((35 + km / 12.5) / 5) * 5;
}

/** Local arrival time for a local departure time. */
export function arrivalLocal(origin: string, destination: string, departLocal: string): string | null {
  const minutes = flightMinutes(origin, destination);
  if (minutes == null) return null;
  const shift = (AIRPORTS[destination].utc - AIRPORTS[origin].utc) * 60;
  return addMinutes(departLocal, minutes + shift);
}

function hash(text: string): number {
  let h = 7;
  for (const ch of text) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return h;
}

/** Stable, made-up details for the trip page (seat, gate, aircraft). */
export function tripExtras(code: string, flight: string) {
  const h = hash(code + flight);
  const row = 8 + (h % 24);
  const seat = `${row}${"ACDF"[h % 4]}`;
  const gate = `${"BCEF"[(h >> 3) % 4]}${10 + ((h >> 5) % 18)}`;
  const aircraft = ["Airbus A321neo", "Boeing 737 MAX 8", "Airbus A320", "Boeing 737-900"][(h >> 7) % 4];
  const terminal = String(1 + ((h >> 9) % 3));
  return { seat, gate, aircraft, terminal };
}
