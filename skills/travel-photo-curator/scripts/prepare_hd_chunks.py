#!/usr/bin/env python3
"""Extract native-resolution video keyframes, group strict near-duplicate bursts, and emit HD inspection chunks."""

import argparse
import datetime
import json
import math
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except ImportError:
    pass


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def extract_hd_keyframe(root: Path, vid_dir: Path, idx: int, rec: dict) -> Path | None:
    if rec["kind"] != "video":
        return None
    out = vid_dir / f"{idx:04d}.jpg"
    if out.exists() and out.stat().st_size > 5000:
        return out
    src = root / rec["name"]
    dur = float(rec.get("duration") or 0)
    ss = f"{max(0.2, min(dur * 0.4, 3.0)):.2f}" if dur > 0.5 else "0.0"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", ss, "-i", str(src), "-vframes", "1", "-q:v", "3", str(out)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if not out.exists() or out.stat().st_size < 1000:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vframes", "1", "-q:v", "3", str(out)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    return out if out.exists() else None


def compute_signature(root: Path, vid_dir: Path, idx: int, rec: dict):
    ts = datetime.datetime.fromisoformat(rec["ts_local"][:19])
    path = (root / rec["name"]) if rec["kind"] == "photo" else (vid_dir / f"{idx:04d}.jpg")
    if not path.exists():
        return idx, ts, None, None, 0.0
    try:
        with Image.open(path) as im:
            if hasattr(im, "draft"):
                im.draft("RGB", (256, 256))
            im = ImageOps.exif_transpose(im).convert("RGB")
            small = np.array(im.resize((9, 8), Image.Resampling.BILINEAR).convert("L"), dtype=np.int16)
            dhash = (small[:, 1:] > small[:, :-1]).flatten().astype(np.uint8)
            rgb = np.array(im.resize((64, 64), Image.Resampling.BILINEAR))
            hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
            ar = round(im.width / max(1, im.height), 2)
            return idx, ts, dhash, hist.flatten().astype(np.float32), ar
    except Exception as exc:
        print(f"Signature warning [{idx}] {rec['name']}: {exc}")
        return idx, ts, None, None, 0.0


def build_geo_hint(rec: dict, clusters: list[dict]) -> str:
    if not clusters or "lat" not in rec or "lon" not in rec:
        return ""
    best = min(clusters, key=lambda c: haversine_m(rec["lat"], rec["lon"], c["lat"], c["lon"]))
    addr = best.get("address", {})
    city = (addr.get("city") or addr.get("municipality") or addr.get("county") or "").replace("市", "")
    poi = best.get("name") or addr.get("tourism") or addr.get("leisure") or addr.get("suburb") or addr.get("road") or ""
    if city and poi:
        return f"{city}_{poi}"
    return city or poi


def main():
    parser = argparse.ArgumentParser(description="Extract HD video keyframes, group strict bursts, and create inspection chunks.")
    parser.add_argument("--dir", required=True, help="Target photo/video directory")
    parser.add_argument("--work-dir", required=True, help="Working directory containing metadata.json")
    parser.add_argument("--chunk-size", type=int, default=65, help="Max original images per inspection chunk (default 65)")
    parser.add_argument("--max-burst-gap", type=float, default=45.0, help="Max seconds between frames in a burst (default 45)")
    parser.add_argument("--workers", type=int, default=8, help="Parallel worker threads")
    args = parser.parse_args()

    root = Path(args.dir).resolve()
    work = Path(args.work_dir).resolve()
    vid_dir = work / "vid_frames_hd"
    chunk_dir = work / "chunks"
    vid_dir.mkdir(parents=True, exist_ok=True)
    chunk_dir.mkdir(parents=True, exist_ok=True)

    meta = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
    items = meta["files"]

    geo_path = work / "clusters_geo.json"
    clusters = list(json.loads(geo_path.read_text(encoding="utf-8")).values()) if geo_path.exists() else []

    video_jobs = [(i, r) for i, r in enumerate(items) if r["kind"] == "video"]
    if video_jobs:
        print(f"Extracting native-resolution keyframes for {len(video_jobs)} videos...")
        with ThreadPoolExecutor(max_workers=max(2, args.workers // 2)) as ex:
            list(ex.map(lambda job: extract_hd_keyframe(root, vid_dir, job[0], job[1]), video_jobs))

    print(f"Computing visual signatures for {len(items)} items...")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        sigs = list(ex.map(lambda job: compute_signature(root, vid_dir, job[0], job[1]), enumerate(items)))

    groups = []
    for idx, ts, dhash, hist, ar in sigs:
        rec = items[idx]
        joined = False
        if groups and dhash is not None and hist is not None:
            g = groups[-1]
            rep_hash, rep_hist = g["rep_sig"]
            dt = (ts - g["last_ts"]).total_seconds()
            if (
                rep_hash is not None
                and g["kind"] == rec["kind"]
                and g["source"] == rec["source"]
                and abs(ar - g["ar"]) <= 0.18
                and 0 <= dt <= args.max_burst_gap
            ):
                ham = int(np.sum(dhash != rep_hash))
                corr = float(cv2.compareHist(hist.reshape(-1, 1), rep_hist.reshape(-1, 1), cv2.HISTCMP_CORREL))
                if (dt <= args.max_burst_gap and ham <= 10 and corr >= 0.86) or (dt <= 12 and ham <= 16 and corr >= 0.88):
                    g["members"].append(idx)
                    g["last_ts"] = ts
                    joined = True
        if not joined:
            groups.append({
                "gid": len(groups),
                "rep_idx": idx,
                "members": [idx],
                "kind": rec["kind"],
                "source": rec["source"],
                "ar": ar,
                "first_ts": ts,
                "last_ts": ts,
                "rep_sig": (dhash, hist),
            })

    out_groups = []
    for g in groups:
        rec = items[g["rep_idx"]]
        rep_path = (root / rec["name"]) if rec["kind"] == "photo" else (vid_dir / f"{g['rep_idx']:04d}.jpg")
        out_groups.append({
            "gid": g["gid"],
            "rep_idx": g["rep_idx"],
            "rep_file": rec["name"],
            "rep_path": str(rep_path),
            "kind": g["kind"],
            "source": g["source"],
            "geo_hint": build_geo_hint(rec, clusters),
            "first_ts": g["first_ts"].strftime("%Y%m%d_%H%M%S"),
            "last_ts": g["last_ts"].strftime("%Y%m%d_%H%M%S"),
            "members": g["members"],
            "member_files": [items[m]["name"] for m in g["members"]],
        })

    (work / "burst_groups.json").write_text(
        json.dumps({"root": str(root), "items": items, "groups": out_groups}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Clear stale chunk files before writing fresh ones
    for old_chunk in chunk_dir.glob("chunk_*.json"):
        old_chunk.unlink()

    num_chunks = max(1, math.ceil(len(out_groups) / max(1, args.chunk_size)))
    per = math.ceil(len(out_groups) / num_chunks)
    for ci in range(num_chunks):
        sub = out_groups[ci * per : (ci + 1) * per]
        if not sub:
            break
        slim = [
            {
                "gid": f"{g['gid']:04d}",
                "path": g["rep_path"],
                "kind": g["kind"],
                "source": g["source"],
                "n": len(g["members"]),
                "ts": g["first_ts"],
                "geo_hint": g["geo_hint"],
            }
            for g in sub
        ]
        (chunk_dir / f"chunk_{ci:02d}.json").write_text(
            json.dumps(slim, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(f"Total visual items: {len(items)} -> Burst groups: {len(out_groups)} -> Chunks: {num_chunks} (size ~{per})")
    print(f"Saved burst_groups.json and chunks in {chunk_dir}")


if __name__ == "__main__":
    main()
