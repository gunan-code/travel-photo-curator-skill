#!/usr/bin/env python3
"""Cluster GPS coordinates and politely reverse-geocode centroids via OpenStreetMap Nominatim."""

import argparse
import json
import math
import time
from pathlib import Path

import requests


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def cluster_points(files: list[dict], radius_m: float) -> list[dict]:
    clusters: list[dict] = []
    for rec in files:
        if "lat" not in rec or "lon" not in rec:
            continue
        best_idx = None
        best_d = radius_m
        for idx, cl in enumerate(clusters):
            d = haversine_m(rec["lat"], rec["lon"], cl["lat"], cl["lon"])
            if d < best_d:
                best_d = d
                best_idx = idx
        day = rec["ts_local"][:10]
        if best_idx is not None:
            cl = clusters[best_idx]
            n = cl["n"]
            cl["lat"] = round((cl["lat"] * n + rec["lat"]) / (n + 1), 6)
            cl["lon"] = round((cl["lon"] * n + rec["lon"]) / (n + 1), 6)
            cl["n"] += 1
            cl["days"].add(day)
            cl["first_ts"] = min(cl["first_ts"], rec["ts_local"])
        else:
            clusters.append({
                "idx": len(clusters),
                "lat": rec["lat"],
                "lon": rec["lon"],
                "n": 1,
                "days": {day},
                "first_ts": rec["ts_local"],
            })
    for cl in clusters:
        cl["days"] = sorted(cl["days"])
    return clusters


def main():
    parser = argparse.ArgumentParser(description="Cluster GPS points and reverse-geocode via Nominatim.")
    parser.add_argument("--work-dir", required=True, help="Working directory containing metadata.json")
    parser.add_argument("--radius-m", type=float, default=350.0, help="Spatial clustering radius in meters (default 350)")
    parser.add_argument("--lang", default="zh-CN", help="Accept-Language header for Nominatim (default zh-CN)")
    parser.add_argument("--zoom", type=int, default=17, help="Nominatim zoom level (default 17)")
    parser.add_argument("--rate-limit", type=float, default=1.05, help="Seconds between Nominatim requests (min 1.0)")
    parser.add_argument("--user-agent", default="TravelPhotoCuratorSkill/1.0 (local photo organizing)", help="HTTP User-Agent")
    parser.add_argument("--skip-network", action="store_true", help="Only cluster coordinates without calling Nominatim")
    args = parser.parse_args()

    work = Path(args.work_dir).resolve()
    meta_path = work / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    clusters = cluster_points(meta["files"], args.radius_m)

    geo_path = work / "clusters_geo.json"
    cache = json.loads(geo_path.read_text(encoding="utf-8")) if geo_path.exists() else {}

    print(f"Found {len(clusters)} GPS clusters (radius={args.radius_m}m).")

    if not args.skip_network:
        session = requests.Session()
        session.headers.update({"User-Agent": args.user_agent})
        for i, cl in enumerate(clusters):
            key = f"{cl['lat']:.6f},{cl['lon']:.6f}"
            if key in cache and "err" not in cache[key]:
                cache[key]["idx"] = cl["idx"]
                cache[key]["n"] = cl["n"]
                cache[key]["days"] = cl["days"]
                cache[key]["first_ts"] = cl["first_ts"]
                continue
            try:
                resp = session.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={
                        "lat": cl["lat"],
                        "lon": cl["lon"],
                        "format": "jsonv2",
                        "accept-language": args.lang,
                        "zoom": args.zoom,
                        "addressdetails": 1,
                    },
                    timeout=15,
                )
                if resp.status_code == 200:
                    d = resp.json()
                    cache[key] = {
                        **cl,
                        "name": d.get("name", ""),
                        "category": d.get("category", ""),
                        "type": d.get("type", ""),
                        "address": d.get("address", {}),
                        "display_name": d.get("display_name", ""),
                    }
                else:
                    cache[key] = {**cl, "err": f"HTTP {resp.status_code}"}
            except Exception as exc:
                cache[key] = {**cl, "err": str(exc)}

            if (i + 1) % 10 == 0 or (i + 1) == len(clusters):
                geo_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"Geocode progress: {i + 1}/{len(clusters)}", flush=True)
            time.sleep(max(1.0, args.rate_limit))
    else:
        for cl in clusters:
            key = f"{cl['lat']:.6f},{cl['lon']:.6f}"
            cache.setdefault(key, {**cl, "name": "", "address": {}, "display_name": ""})

    geo_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    # Write human-readable chronological cluster summary
    ordered = sorted(cache.values(), key=lambda x: x.get("first_ts", ""))
    lines = []
    for cl in ordered:
        addr = cl.get("address", {})
        city = addr.get("city") or addr.get("municipality") or addr.get("county") or addr.get("state") or ""
        sub = addr.get("city_district") or addr.get("district") or addr.get("suburb") or ""
        poi = cl.get("name") or ""
        road = addr.get("tourism") or addr.get("leisure") or addr.get("historic") or addr.get("road") or ""
        days = ",".join(cl.get("days", []))
        lines.append(
            f"[{cl['idx']:03d}] n={cl['n']:3d} {cl.get('first_ts', '')[:16]} "
            f"({cl['lat']:.4f},{cl['lon']:.4f}) | {city} {sub} | poi={poi} | hint={road} | days={days}"
        )
    summary_path = work / "clusters_summary.txt"
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {geo_path} and {summary_path}")


if __name__ == "__main__":
    main()
