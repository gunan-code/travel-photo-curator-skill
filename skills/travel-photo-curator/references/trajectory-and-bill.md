# Trajectory, Transit & Expense-Bill Forensics Guide

Use this reference when executing Module B (route reconstruction, transport mode inference, step-count reconciliation, and optional spending-bill cross-checking).

## 1. Signal Extraction Pipeline

Run `scripts/analyze_journey.py --work-dir "<work_dir>"` to produce `<work_dir>/journey_analysis.txt`, which combines:
- Chronological GPS legs with Haversine distance (`km`), elapsed duration (`min`), and implied average speed (`km/h`);
- Automatic filtering of single-point GPS glitch spikes (e.g., jumping > 0.8 km and snapping back within a few minutes inside concrete buildings or tunnels);
- Visual transit clues extracted from renamed titles (boarding passes, aircraft, train/subway signs, station waterboards, buses, shared bikes, cable cars);
- Daily active time windows and recurring night/morning GPS coordinates (**accommodation anchors**).

## 2. Speed & Evidence Classification Heuristics

Never rely on speed alone — always combine speed with visual clues and real-world geography:

| Pattern | Likely Mode | Verification Clues |
| :--- | :--- | :--- |
| `> 280 km/h` or airport-to-airport jump | **Flight** | Boarding pass, gate sign, wing/cloud photos, taxiway signs |
| `70–350 km/h` intercity + railway station | **HSR / Intercity / Regular Train** | Check-in gate, platform sign, train waterboard (`G/D/C/Z/T/K`), window scenery; cross-check schedules via web search |
| `10–60 km/h` urban hop between transit nodes | **Subway / Light Rail / Bus / Taxi** | Station sign, carriage map, bus stop LED; distinguish subway vs taxi by time, route alignment, and bill |
| `0–6.5 km/h` continuous trace (`<= 4.5 km`) | **Walking** | Scenic loops, parks, museum clusters, street photography |
| `7–15 km/h` short urban hop | **Bus / Metro / Shared Bike** | Caution: photographing a parked shared bike does NOT prove the user rode one! Always mark as inference until confirmed by bill |

## 3. Reconciling Real Step Counts & Walking Distance

When the user supplies total steps and walking distance (e.g., from phone health data):
- Compute daily averages and average stride length (`walking_meters / total_steps`). Sightseeing + museum/park strolling typically yields `0.55–0.65 m/step` (shorter than brisk flat walking at `0.70–0.75 m/step`).
- Expect real walking distance to be **1.5×–2.0×** the sum of raw photo-to-photo slow GPS straight-line distances, due to:
  1. Street grid & park-path detour factor (`~1.3×–1.4×`);
  2. Indoor/no-GPS walking inside museums, palaces, malls, transit transfer corridors, and mountain stairs;
  3. Camera-only shooting segments where the phone logged few or no GPS points;
  4. Unphotographed daily commutes between accommodation and the nearest metro/bus stop.

## 4. Cross-Checking Against a Spending Bill

When the user later shares a spending bill:
1. **Parse every item programmatically in Python** (never do mental arithmetic across dozens of rows!).
2. **Watch for transit passes & top-ups**: Large lump-sum metro charges (e.g., 24h / 72h / 168h electronic metro passes) often explain why a series of subsequent rides have zero per-ride charges until the exact hour the pass expires! Verify official pass fares via web search.
3. **Avoid double-counting**: If the bill includes both a pass/top-up AND a separate breakdown of individual rides covered by that pass, report both face value and actual paid amount clearly.
4. **Score blind predictions transparently**: Present a clear comparison table of what matched vs. what surprised/reversed (e.g., 0 shared-bike rides, exact bus vs taxi segments).
5. **Respect privacy**: Never assume omitted lodging/tickets are "free" unless the user explains them; simply note them as unlisted in the provided bill.
