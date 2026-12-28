#!/usr/bin/env python3
"""Reconstruct day-by-day GPS trajectories, filter glitches, extract transit clues, and classify movement legs."""

import argparse
import datetime
import json
import math
import re
from collections import defaultdict
from pathlib import Path

TRANSIT_RE = re.compile(
    r"(地铁|号线|站台|进站|出站|检票|高铁|动车|列车|水牌|特快|普快|普客|慢车|绿皮|旅游专列|"
    r"(?<![A-Za-z0-9])[XGTKDCSZNVY]\d{1,4}(?![A-Za-z0-9])|"
    r"登机|航班|机场|客机|机翼|滑行|航拍|起飞|降落|缆车|公交|电车|巴士|单车|骑行|共享|出租|TAXI|"
    r"网约|高架|高速|火车|铁路|车厢|机舱|airport|flight|metro|subway|station|train|bus|ferry)",
    re.IGNORECASE,
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def main():
    parser = argparse.ArgumentParser(description="Analyze daily GPS tracks, transit clues, and movement distances.")
    parser.add_argument("--work-dir", required=True, help="Working directory with metadata.json (and optional rename_executed_log.json)")
    parser.add_argument("--min-leg-km", type=float, default=0.35, help="Minimum anchor displacement in km to log (default 0.35)")
    parser.add_argument("--min-dwell-min", type=float, default=25.0, help="Minimum dwell gap in minutes to log (default 25)")
    args = parser.parse_args()

    work = Path(args.work_dir).resolve()
    meta = json.loads((work / "metadata.json").read_text(encoding="utf-8"))

    rename_map: dict[str, dict] = {}
    log_path = work / "rename_executed_log.json"
    if log_path.exists():
        for entry in json.loads(log_path.read_text(encoding="utf-8")):
            if entry.get("kind") != "raw":
                rename_map[entry["old"]] = entry

    records = []
    for m in meta["files"]:
        ren = rename_map.get(m["name"], {})
        ts = datetime.datetime.fromisoformat(m["ts_local"][:19])
        records.append({
            "name": ren.get("new") or m["name"],
            "source": m.get("source", "unknown"),
            "kind": m.get("kind", "photo"),
            "ts": ts,
            "day": ts.strftime("%Y-%m-%d"),
            "lat": m.get("lat"),
            "lon": m.get("lon"),
            "title": ren.get("title") or ren.get("caption") or Path(m["name"]).stem,
            "loc_override": ren.get("loc_override") or "",
        })
    records.sort(key=lambda r: (r["ts"], r["name"]))

    by_day: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_day[r["day"]].append(r)

    lines: list[str] = []
    grand = defaultdict(float)
    summary_rows = []

    for day in sorted(by_day):
        recs = by_day[day]
        gps_recs = [r for r in recs if r["lat"] is not None and r["lon"] is not None]
        cam_recs = [r for r in recs if r["source"] == "camera"]
        t0, t1 = recs[0]["ts"].strftime("%H:%M"), recs[-1]["ts"].strftime("%H:%M")

        lines.append("=" * 92)
        lines.append(f"DAY {day} | total={len(recs)} (gps={len(gps_recs)}, camera={len(cam_recs)}) | active={t0}-{t1}")
        lines.append("=" * 92)

        tclues = [r for r in recs if TRANSIT_RE.search(r["title"]) or TRANSIT_RE.search(r["loc_override"])]
        if tclues:
            lines.append("  [TRANSIT CLUES]")
            seen = set()
            for r in tclues:
                key = (r["ts"].strftime("%H:%M"), r["title"])
                if key in seen:
                    continue
                seen.add(key)
                gstr = f"({r['lat']:.4f},{r['lon']:.4f})" if r["lat"] is not None else "(no-gps)"
                lo = f" [{r['loc_override']}]" if r["loc_override"] else ""
                lines.append(f"    {r['ts'].strftime('%H:%M:%S')} {r['source']:6s} {gstr:20s} {r['title']}{lo}")

        # Filter isolated single-point GPS glitches
        clean_gps = []
        for i, r in enumerate(gps_recs):
            if 0 < i < len(gps_recs) - 1:
                p, n = gps_recs[i - 1], gps_recs[i + 1]
                d1 = haversine_km(p["lat"], p["lon"], r["lat"], r["lon"])
                d2 = haversine_km(r["lat"], r["lon"], n["lat"], n["lon"])
                d12 = haversine_km(p["lat"], p["lon"], n["lat"], n["lon"])
                dt_tot = (n["ts"] - p["ts"]).total_seconds()
                if d1 > 0.8 and d2 > 0.8 and d12 < 0.4 and dt_tot < 600:
                    lines.append(f"    [GPS-GLITCH-FILTERED] {r['ts'].strftime('%H:%M:%S')} ({r['lat']:.4f},{r['lon']:.4f}) {r['title']}")
                    continue
            clean_gps.append(r)

        day_cat = defaultdict(float)
        lines.append(f"  [MOVEMENT LEGS (>={args.min_leg_km}km or >={args.min_dwell_min}min)]")
        prev = None
        anchor = None
        for r in clean_gps:
            if prev is not None:
                dkm = haversine_km(prev["lat"], prev["lon"], r["lat"], r["lon"])
                dt_h = max(1.0, (r["ts"] - prev["ts"]).total_seconds()) / 3600.0
                spd = dkm / dt_h
                if dkm >= 0.03:
                    if spd > 280:
                        cat = "FLIGHT"
                    elif spd > 75 and dkm > 8:
                        cat = "INTERCITY_RAIL"
                    elif spd <= 6.8 and dkm <= 4.5:
                        cat = "WALK"
                    elif spd <= 14.0 and dkm <= 6.0:
                        cat = "SLOW_URBAN"
                    else:
                        cat = "URBAN_TRANSIT"
                    day_cat[cat] += dkm
                    grand[cat] += dkm

            if anchor is None:
                anchor = r
                lines.append(f"    START {r['ts'].strftime('%H:%M')} ({r['lat']:.4f},{r['lon']:.4f}) {r['title']}")
            else:
                dkm_a = haversine_km(anchor["lat"], anchor["lon"], r["lat"], r["lon"])
                dt_m = (r["ts"] - anchor["ts"]).total_seconds() / 60.0
                if dkm_a >= args.min_leg_km or dt_m >= args.min_dwell_min:
                    spd_a = dkm_a / max(0.01, dt_m / 60.0)
                    lo = f" [{r['loc_override']}]" if r["loc_override"] else ""
                    lines.append(
                        f"    -> {r['ts'].strftime('%H:%M')} ({r['lat']:.4f},{r['lon']:.4f}) "
                        f"d={dkm_a:6.2f}km dt={dt_m:5.1f}m v={spd_a:5.1f}km/h | {r['title']}{lo}"
                    )
                    anchor = r
            prev = r

        if clean_gps and anchor is not clean_gps[-1]:
            r = clean_gps[-1]
            dkm_a = haversine_km(anchor["lat"], anchor["lon"], r["lat"], r["lon"])
            dt_m = (r["ts"] - anchor["ts"]).total_seconds() / 60.0
            lines.append(f"    END   {r['ts'].strftime('%H:%M')} ({r['lat']:.4f},{r['lon']:.4f}) d={dkm_a:6.2f}km dt={dt_m:5.1f}m | {r['title']}")

        summary_rows.append((day, len(recs), t0, t1, day_cat["WALK"], day_cat["SLOW_URBAN"], day_cat["URBAN_TRANSIT"], day_cat["INTERCITY_RAIL"], day_cat["FLIGHT"]))

    lines.append("\n" + "=" * 92)
    lines.append("GRAND TOTAL STRAIGHT-LINE GPS BY CATEGORY (km):")
    for k in ("WALK", "SLOW_URBAN", "URBAN_TRANSIT", "INTERCITY_RAIL", "FLIGHT"):
        lines.append(f"  {k:16s}: {grand[k]:8.2f} km")
    lines.append("=" * 92)
    lines.append(f"{'Day':10s} {'Cnt':>4s} {'Active':11s} {'Walk':>6s} {'Slow':>6s} {'Urban':>7s} {'Rail':>7s} {'Flight':>8s}")
    for row in summary_rows:
        d, cnt, t0, t1, w, s, u, r, f = row
        lines.append(f"{d:10s} {cnt:4d} {t0}-{t1} {w:6.2f} {s:6.2f} {u:7.2f} {r:7.2f} {f:8.2f}")

    out_path = work / "journey_analysis.txt"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {out_path}")
    print("\n".join(lines[-min(25, len(lines)):]))


if __name__ == "__main__":
    main()
