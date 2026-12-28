#!/usr/bin/env python3
"""Scan EXIF/video metadata, GPS coverage, and RAW+JPG pairing for a photo directory."""

import argparse
import collections
import datetime
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except ImportError:
    pass

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
RAW_EXTS = {".cr3", ".cr2", ".arw", ".nef", ".dng", ".raf", ".orf", ".rw2", ".pef"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi"}

PHONE_MAKES = {
    "apple", "xiaomi", "redmi", "huawei", "honor", "oppo", "vivo", "oneplus",
    "samsung", "google", "realme", "meizu", "motorola", "nothing",
}
CAMERA_MAKES = {
    "canon", "sony", "nikon", "fujifilm", "panasonic", "olympus",
    "om digital solutions", "leica", "ricoh", "pentax", "hasselblad", "sigma", "dji",
}


def dms_to_deg(dms, ref):
    if not dms or not ref:
        return None
    try:
        def to_float(x):
            if hasattr(x, "numerator"):
                return float(x.numerator) / float(x.denominator) if x.denominator else 0.0
            if isinstance(x, tuple):
                return float(x[0]) / float(x[1]) if x[1] else 0.0
            return float(x)

        d, m, s = [to_float(v) for v in dms]
        deg = d + m / 60.0 + s / 3600.0
        if isinstance(ref, bytes):
            ref = ref.decode("ascii", errors="ignore")
        if ref.upper() in ("S", "W"):
            deg = -deg
        return round(deg, 6)
    except Exception:
        return None


def parse_iso6709(text: str):
    m = re.match(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", text.strip())
    if m:
        return round(float(m.group(1)), 6), round(float(m.group(2)), 6)
    return None, None


def classify_source(fname: str, make: str, tags: dict | None = None) -> str:
    mk = (make or "").strip().lower()
    for p in PHONE_MAKES:
        if p in mk:
            return "phone"
    for c in CAMERA_MAKES:
        if c in mk:
            return "camera"
    if tags:
        blob = " ".join(f"{k}:{v}" for k, v in tags.items()).lower()
        if "android" in blob or "apple" in blob or "xiaomi" in blob:
            return "phone"
        if "canon" in blob or "caep" in blob or "sony" in blob or "nikon" in blob:
            return "camera"
    upper = fname.upper()
    if upper.startswith(("MVIMG_", "VID_", "PXL_", "IMG_20", "WX_CAMERA")):
        return "phone"
    if re.match(r"^(_MG_|IMG_|DSC|DSCF|MVI_|C\d{4}|P\d{7})", upper):
        return "camera"
    return "unknown"


def parse_photo(root: Path, fname: str) -> dict:
    path = root / fname
    info = {
        "name": fname,
        "kind": "photo",
        "ext": path.suffix,
        "size": path.stat().st_size,
        "mtime": datetime.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
    }
    make = ""
    try:
        with Image.open(path) as img:
            info["w"], info["h"] = img.size
            exif = img.getexif()
            if exif:
                make = str(exif.get(271, "")).strip()
                info["make"] = make
                info["model"] = str(exif.get(272, "")).strip()
                info["dt_main"] = str(exif.get(306, "")).strip()
                exif_ifd = exif.get_ifd(0x8769)
                if exif_ifd:
                    info["dt_orig"] = str(exif_ifd.get(36867, "")).strip()
                    info["dt_dig"] = str(exif_ifd.get(36868, "")).strip()
                    info["offset"] = str(exif_ifd.get(36881, "")).strip()
                gps_ifd = exif.get_ifd(0x8825)
                if gps_ifd:
                    lat = dms_to_deg(gps_ifd.get(2), gps_ifd.get(1))
                    lon = dms_to_deg(gps_ifd.get(4), gps_ifd.get(3))
                    if lat is not None and lon is not None and (lat != 0 or lon != 0):
                        info["lat"] = lat
                        info["lon"] = lon
    except Exception as exc:
        info["err"] = str(exc)
    info["source"] = classify_source(fname, make)
    return info


def parse_video(root: Path, fname: str) -> dict:
    path = root / fname
    info = {
        "name": fname,
        "kind": "video",
        "ext": path.suffix,
        "size": path.stat().st_size,
        "mtime": datetime.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
    }
    tags = {}
    make = ""
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        data = json.loads(proc.stdout) if proc.stdout else {}
        fmt = data.get("format", {})
        info["duration"] = round(float(fmt.get("duration", 0) or 0), 3)
        tags = fmt.get("tags", {}) or {}
        if "creation_time" in tags:
            info["creation_time"] = tags["creation_time"]
        make = tags.get("com.android.manufacturer") or tags.get("make") or ""
        model = tags.get("com.xiaomi.product.marketname") or tags.get("com.android.model") or tags.get("model") or ""
        if make:
            info["make"] = str(make).strip()
        if model:
            info["model"] = str(model).strip()
        for key in ("location", "location-eng", "com.apple.quicktime.location.ISO6709"):
            if tags.get(key):
                lat, lon = parse_iso6709(str(tags[key]))
                if lat is not None and lon is not None:
                    info["lat"] = lat
                    info["lon"] = lon
                    break
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video":
                info["w"] = stream.get("width")
                info["h"] = stream.get("height")
                break
    except FileNotFoundError:
        info["err"] = "ffprobe not found on PATH"
    except Exception as exc:
        info["err"] = str(exc)
    info["source"] = classify_source(fname, make, tags)
    return info


def parse_local_ts(rec: dict, tz_offset: float) -> str:
    if rec["kind"] == "photo":
        for field in ("dt_orig", "dt_dig", "dt_main"):
            val = rec.get(field) or ""
            if len(val) >= 19:
                try:
                    dt = datetime.datetime.strptime(val[:19], "%Y:%m:%d %H:%M:%S")
                    return dt.strftime("%Y-%m-%dT%H:%M:%S")
                except ValueError:
                    pass
    else:
        ct = rec.get("creation_time") or ""
        if ct and len(ct) >= 19:
            try:
                if ct.endswith("Z"):
                    dt = datetime.datetime.strptime(ct[:19], "%Y-%m-%dT%H:%M:%S") + datetime.timedelta(hours=tz_offset)
                else:
                    dt = datetime.datetime.fromisoformat(ct[:19])
                return dt.strftime("%Y-%m-%dT%H:%M:%S")
            except ValueError:
                pass
    return rec["mtime"][:19]


def main():
    parser = argparse.ArgumentParser(description="Scan travel album EXIF, video metadata, GPS, and RAW pairs.")
    parser.add_argument("--dir", required=True, help="Target photo/video directory (root files only)")
    parser.add_argument("--work-dir", required=True, help="External working directory for metadata outputs")
    parser.add_argument("--tz-offset", type=float, default=8.0, help="Local timezone offset from UTC (hours, default 8)")
    parser.add_argument("--workers", type=int, default=8, help="Parallel worker threads")
    args = parser.parse_args()

    root = Path(args.dir).resolve()
    work = Path(args.work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)

    root_files = sorted(p.name for p in root.iterdir() if p.is_file())
    subdirs = sorted(p.name for p in root.iterdir() if p.is_dir())

    photos = [f for f in root_files if Path(f).suffix.lower() in PHOTO_EXTS]
    raws = [f for f in root_files if Path(f).suffix.lower() in RAW_EXTS]
    videos = [f for f in root_files if Path(f).suffix.lower() in VIDEO_EXTS]
    other = [f for f in root_files if f not in set(photos) | set(raws) | set(videos)]

    raw_by_stem: dict[str, list[str]] = collections.defaultdict(list)
    for rf in raws:
        raw_by_stem[Path(rf).stem.lower()].append(rf)
    photo_stems = {Path(f).stem.lower() for f in photos}
    orphan_raws = sorted(rf for stem, rlist in raw_by_stem.items() if stem not in photo_stems for rf in rlist)

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        results.extend(ex.map(lambda f: parse_photo(root, f), photos))
    with ThreadPoolExecutor(max_workers=max(2, args.workers // 2)) as ex:
        results.extend(ex.map(lambda f: parse_video(root, f), videos))

    for rec in results:
        rec["ts_local"] = parse_local_ts(rec, args.tz_offset)
        if rec["kind"] == "photo":
            paired = raw_by_stem.get(Path(rec["name"]).stem.lower(), [])
            if paired:
                rec["paired_raws"] = paired

    results.sort(key=lambda r: (r["ts_local"], r["name"]))

    out_path = work / "metadata.json"
    payload = {
        "root": str(root),
        "tz_offset": args.tz_offset,
        "subdirs_skipped": subdirs,
        "other_files_skipped": other,
        "orphan_raws": orphan_raws,
        "files": results,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Root: {root}")
    print(f"Photos: {len(photos)} | Videos: {len(videos)} | Paired RAWs: {len(raws) - len(orphan_raws)} | Orphan RAWs: {len(orphan_raws)}")
    if subdirs:
        print(f"Skipped subdirectories ({len(subdirs)}): {', '.join(subdirs)}")
    if other:
        print(f"Skipped non-media root files ({len(other)}): {', '.join(other[:10])}")

    cov = collections.defaultdict(lambda: [0, 0])
    by_day = collections.defaultdict(lambda: collections.Counter())
    models = collections.defaultdict(set)
    errs = 0
    for r in results:
        key = (r["source"], r["kind"])
        cov[key][0] += 1
        if "lat" in r:
            cov[key][1] += 1
        day = r["ts_local"][:10]
        by_day[day][r["source"]] += 1
        if "lat" in r:
            by_day[day]["gps"] += 1
        if r.get("model"):
            models[r["source"]].add(r["model"])
        if "err" in r:
            errs += 1

    print("\nGPS coverage by (source, kind):")
    for k, (tot, gps) in sorted(cov.items()):
        print(f"  {k}: {gps}/{tot}")
    print("\nDetected devices:", {k: sorted(v) for k, v in models.items()})
    print("\nBy date:")
    for d in sorted(by_day):
        c = by_day[d]
        print(f"  {d}: phone={c['phone']:4d} camera={c['camera']:4d} unknown={c['unknown']:3d} gps={c['gps']:4d}")
    print(f"\nErrors: {errs}")
    print(f"Saved metadata to {out_path}")


if __name__ == "__main__":
    main()
