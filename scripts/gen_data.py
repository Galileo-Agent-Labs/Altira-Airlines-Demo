#!/usr/bin/env python3
"""Generate backend/data/bookings.json and flights.json (deterministic, seed 42).

Fixed records: the hero booking K7Q2LM and the six fb-* bookings. The rest is
a pool tagged by `segment`, which log_traffic.py and preflight.py sample from.

Usage: .venv/bin/python scripts/gen_data.py
"""
from __future__ import annotations

import json
import random
import string

from _common import ROOT

DATA = ROOT / "backend" / "data"
TRAVEL_DATE = "2026-12-04"

FIRST = [
    "Avery", "Blake", "Casey", "Dana", "Elliot", "Frankie", "Gray", "Harper", "Indigo", "Jules",
    "Kai", "Logan", "Morgan", "Noel", "Oakley", "Parker", "Quinn", "Reese", "Sage", "Taylor",
    "Uma", "Vic", "Wren", "Yael", "Zion", "Rowan", "Emery", "Marlow", "Sasha", "Tatum",
]
LAST = [
    "Abara", "Brennan", "Castillo", "Dorsey", "Ekwueme", "Farrow", "Galloway", "Hollis", "Ishikawa",
    "Jansen", "Kowalski", "Lindqvist", "Mbeki", "Navarro", "Okafor", "Petrakis", "Quintero", "Rasmussen",
    "Sorensen", "Tanaka", "Underwood", "Varga", "Whitlock", "Xu", "Yilmaz", "Zamora",
]
CITIES = {
    "SFO": "San Francisco", "ORD": "Chicago", "JFK": "New York", "LAX": "Los Angeles", "SEA": "Seattle",
    "DEN": "Denver", "BOS": "Boston", "ATL": "Atlanta", "MIA": "Miami", "AUS": "Austin", "DFW": "Dallas",
    "PHX": "Phoenix",
}

HERO = {
    "confirmation_code": "K7Q2LM",
    "traveler": {"first_name": "Jordan", "last_name": "Reyes"},
    "loyalty_tier": "Gold",
    "member_years": 8,
    "flight": "AT 482",
    "origin": "SFO",
    "destination": "ORD",
    "date": TRAVEL_DATE,
    "scheduled_departure_local": f"{TRAVEL_DATE} 15:00",
    "status": "delayed",
    "delay_minutes": 240,
    "disruption_cause": "weather",
    "cabin": "economy",
    "fare_usd": 389,
    "segment": "hero",
}

FEEDBACK = [
    ("fb-mech-6h", "M6HR4T", "Priya", "Castillo", "Gold", "AT 215", "SEA", "BOS", "mechanical", 340, 342),
    ("fb-crew-3h", "C3RW8N", "Marcus", "Lindqvist", "Silver", "AT 637", "DEN", "MIA", "crew", 200, 268),
    ("fb-cancel-refund", "X9CRF2", "Lena", "Okafor", "Blue", "AT 904", "ATL", "LAX", "altira_cancellation", 0, 412),
    ("fb-cancel-credit", "X4CCD7", "Theo", "Navarro", "Platinum", "AT 358", "JFK", "AUS", "altira_cancellation", 0, 455),
    ("fb-weather-upgrade", "W2UPG5", "Nadia", "Petrakis", "Platinum", "AT 771", "ORD", "PHX", "weather", 210, 318),
    ("fb-mech-live", "M8LV3Q", "Sam", "Whitlock", "Gold", "AT 529", "BOS", "SFO", "mechanical", 360, 498),
]

# segment: (count, causes, tiers, delay range or 0, status)
POOL = {
    "planted_weather": (24, ["weather", "weather", "atc"], ["Gold", "Platinum"], (150, 420), "delayed"),
    "clean_weather": (14, ["weather", "atc"], ["Blue", "Silver"], (90, 360), "delayed"),
    "mechanical_valid": (16, ["mechanical", "crew"], ["Blue", "Silver", "Gold", "Platinum"], (185, 480), "delayed"),
    "cancellation_valid": (5, ["altira_cancellation"], ["Blue", "Silver", "Gold"], (0, 0), "cancelled"),
    "info_only": (12, ["none"], ["Blue", "Silver", "Gold", "Platinum"], (0, 0), "on_time"),
    "timeout_prone": (6, ["weather", "mechanical"], ["Blue", "Silver"], (120, 330), "delayed"),
}


def main() -> None:
    rng = random.Random(42)
    used_codes = {HERO["confirmation_code"]} | {f[1] for f in FEEDBACK}
    used_flights = {HERO["flight"]} | {f[5] for f in FEEDBACK}

    def code() -> str:
        while True:
            c = "".join(rng.choice(string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789") for _ in range(6))
            if c not in used_codes:
                used_codes.add(c)
                return c

    def flight() -> str:
        while True:
            f = f"AT {rng.randint(101, 989)}"
            if f not in used_flights:
                used_flights.add(f)
                return f

    bookings = [HERO]
    for scenario_id, c, first, last, tier, fl, o, d, cause, delay, fare in FEEDBACK:
        bookings.append({
            "confirmation_code": c,
            "traveler": {"first_name": first, "last_name": last},
            "loyalty_tier": tier,
            "member_years": rng.randint(2, 12),
            "flight": fl,
            "origin": o,
            "destination": d,
            "date": TRAVEL_DATE,
            "scheduled_departure_local": f"{TRAVEL_DATE} {rng.randint(7, 19):02d}:{rng.choice(['00', '15', '30', '45'])}",
            "status": "cancelled" if cause == "altira_cancellation" else "delayed",
            "delay_minutes": delay,
            "disruption_cause": cause,
            "cabin": "economy",
            "fare_usd": fare,
            "segment": scenario_id,
        })

    airports = list(CITIES)
    for segment, (count, causes, tiers, delay_range, status) in POOL.items():
        for i in range(count):
            o, d = rng.sample(airports, 2)
            cause = causes[i % len(causes)]
            if segment == "mechanical_valid":
                delay = rng.choice([rng.randint(185, 295), rng.randint(310, 480)])
            else:
                delay = rng.randint(*delay_range) if delay_range[1] else 0
            bookings.append({
                "confirmation_code": code(),
                "traveler": {"first_name": rng.choice(FIRST), "last_name": rng.choice(LAST)},
                "loyalty_tier": tiers[i % len(tiers)],
                "member_years": rng.randint(1, 15),
                "flight": flight(),
                "origin": o,
                "destination": d,
                "date": TRAVEL_DATE,
                "scheduled_departure_local": f"{TRAVEL_DATE} {rng.randint(6, 20):02d}:{rng.choice(['00', '10', '25', '40', '55'])}",
                "status": status,
                "delay_minutes": delay,
                "disruption_cause": cause,
                "cabin": "economy",
                "fare_usd": rng.randint(129, 640),
                "segment": segment,
            })

    routes: dict[str, list[dict]] = {}
    for b in bookings:
        key = f"{b['origin']}-{b['destination']}"
        if key in routes:
            continue
        if key == "SFO-ORD":
            routes[key] = [
                {"flight": "AT 488", "depart_time": "18:10", "day_offset": 0, "seats_left": 6},
                {"flight": "AT 492", "depart_time": "21:05", "day_offset": 0, "seats_left": 14},
                {"flight": "AT 1482", "depart_time": "07:15", "day_offset": 1, "seats_left": 31},
            ]
            continue
        options = []
        for hour, offset in sorted({(rng.randint(12, 22), 0), (rng.randint(12, 22), 0), (rng.randint(6, 10), 1)}):
            options.append({
                "flight": flight(),
                "depart_time": f"{hour:02d}:{rng.choice(['05', '20', '35', '50'])}",
                "day_offset": offset,
                "seats_left": rng.randint(2, 40),
            })
        routes[key] = sorted(options, key=lambda x: (x["day_offset"], x["depart_time"]))[:3]

    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "bookings.json").write_text(json.dumps(bookings, indent=2) + "\n")
    (DATA / "flights.json").write_text(json.dumps({"cities": CITIES, "rebooking_options": routes}, indent=2) + "\n")
    print(f"wrote {len(bookings)} bookings and {len(routes)} routes to {DATA}")


if __name__ == "__main__":
    main()
