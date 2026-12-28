#!/usr/bin/env python3
"""Merge full-resolution visual captions, validate all invariants, and safely rename photos/RAWs/videos."""

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

FOOD_OR_OBJECT_HINTS = (
    "奶茶", "拿铁", "咖啡", "柠檬茶", "轻乳茶", "米布布", "杨枝甘露", "外卖", "盖饭", "拉面", "粉", "面",
    "粥", "饭", "鸡", "肉", "蛋", "汤", "鱼", "菜", "饼", "面包", "便当", "零食", "牛奶", "雪碧", "果切",
    "杯贴", "贴纸", "小票", "门票", "登机牌", "车票", "水牌", "周边", "立牌", "套组", "螺蛳粉", "麻辣",
    "酸菜鱼", "牛肉", "牛蛙", "炸鸡", "肉夹馍", "煎饼", "豆乳", "麻薯", "黑森林", "蛋糕", "甜点", "果茶",
)

CONFLICTING_LANDMARK_TOKENS = (
    "大剧院", "博物院", "博物馆", "美术馆", "公园", "大学", "图书馆", "体育场",
    "音乐厅", "纪念堂", "纪念馆", "故宫", "天坛", "颐和园", "圆明园", "长城", "机场", "站牌",
)

LANDMARK_SUFFIXES = (
    "公园", "博物院", "博物馆", "美术馆", "寺", "庙", "宫", "殿", "门", "楼", "塔", "堂",
    "站", "商场", "广场", "饭店", "大厦", "新天地", "万象城", "大悦城", "荟聚", "小学",
    "饭庄", "市场", "长城", "机场", "教堂", "西门", "北门", "南门", "东门", "露台",
)

GENERIC_SUFFIXES = ("区", "路", "街", "道", "桥", "商圈", "住宿", "美食", "返程")


def sanitize_token(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s_]+', "", str(text or "")).strip()


def extract_shutter_suffix(stem: str) -> str:
    m = re.search(r"[_-](\d{4,5})$", stem)
    if m:
        return m.group(1)
    m2 = re.search(r"(\d{4,5})$", stem)
    if m2 and not re.match(r"^\d{8}$", stem):
        return m2.group(1)
    return ""


def build_title(cap: str, loc_override: str, include_prefix: bool) -> str:
    clean_cap = sanitize_token(cap)
    if not loc_override:
        return clean_cap

    loc_clean = re.sub(r'[\\/:*?"<>|\s]+', "", loc_override).strip("_")
    place = loc_clean.split("_", 1)[1] if "_" in loc_clean else loc_clean

    if include_prefix and loc_clean:
        if place and place not in clean_cap:
            return f"{loc_clean}_{clean_cap}"
        return f"{loc_clean.split('_')[0]}_{clean_cap}" if "_" in loc_clean else clean_cap

    if (
        place
        and len(place) <= 8
        and not place.endswith(GENERIC_SUFFIXES)
        and not any(h in clean_cap for h in FOOD_OR_OBJECT_HINTS)
        and place not in clean_cap
        and (len(place) < 2 or place[:2] not in clean_cap)
        and len(place) + len(clean_cap) <= 28
        and not any(tok in clean_cap for tok in CONFLICTING_LANDMARK_TOKENS)
        and place.endswith(LANDMARK_SUFFIXES)
    ):
        return f"{place}{clean_cap}"
    return clean_cap


def load_captions(cap_dir: Path) -> dict[str, dict]:
    caps: dict[str, dict] = {}
    files = sorted(cap_dir.glob("*.json"))
    if not files:
        raise RuntimeError(f"No caption JSON files found in {cap_dir}")
    for p in files:
        data = json.loads(p.read_text(encoding="utf-8"))
        entries = data.items() if isinstance(data, dict) else [(x["gid"], x) for x in data]
        for k, v in entries:
            kn = str(int(re.sub(r"\D", "", str(k)))).zfill(4)
            if kn in caps:
                raise RuntimeError(f"Duplicate gid {kn} across caption files")
            if isinstance(v, dict):
                cap = sanitize_token(v.get("caption", ""))
                loc = re.sub(r'[\\/:*?"<>|\s]+', "", str(v.get("loc_override", "") or "")).strip("_")
            else:
                cap = sanitize_token(v)
                loc = ""
            caps[kn] = {"caption": cap, "loc_override": loc}
    return caps


def main():
    parser = argparse.ArgumentParser(description="Validate HD captions and safely rename album files.")
    parser.add_argument("--dir", required=True, help="Target photo/video directory")
    parser.add_argument("--work-dir", required=True, help="Working directory with burst_groups.json and hd_captions/")
    parser.add_argument("--captions-dir", default=None, help="Override captions directory (default <work-dir>/hd_captions)")
    parser.add_argument("--include-location-prefix", action="store_true", help="Include City_Place_ prefix when loc_override is present")
    parser.add_argument("--max-path-len", type=int, default=240, help="Maximum allowed full file path length (default 240)")
    parser.add_argument("--apply", action="store_true", help="Actually execute the rename (omit for dry-run audit)")
    args = parser.parse_args()

    root = Path(args.dir).resolve()
    work = Path(args.work_dir).resolve()
    cap_dir = Path(args.captions_dir).resolve() if args.captions_dir else (work / "hd_captions")

    gdata = json.loads((work / "burst_groups.json").read_text(encoding="utf-8"))
    items = gdata["items"]
    groups = gdata["groups"]
    caps = load_captions(cap_dir)

    expected = {f"{g['gid']:04d}" for g in groups}
    missing = sorted(expected - set(caps.keys()))
    extra = sorted(set(caps.keys()) - expected)
    empty = sorted(k for k, v in caps.items() if not v["caption"])

    print(f"Loaded captions: {len(caps)} (expected {len(expected)})")
    print(f"Missing: {len(missing)} | Extra: {len(extra)} | Empty: {len(empty)}")
    if missing or extra or empty:
        print("Missing sample:", missing[:10], "Extra sample:", extra[:10], "Empty sample:", empty[:10])
        sys.exit(1)

    item_to_group = {midx: g for g in groups for midx in g["members"]}

    disk_files = {p.name for p in root.iterdir() if p.is_file()}
    used_lower: set[str] = set()
    plan: list[dict] = []

    for idx, rec in enumerate(items):
        old_name = rec["name"]
        if old_name not in disk_files:
            raise RuntimeError(f"File missing on disk: {old_name}")
        g = item_to_group[idx]
        gid_str = f"{g['gid']:04d}"
        cap = caps[gid_str]["caption"]
        loc = caps[gid_str]["loc_override"]
        title = build_title(cap, loc, args.include_location_prefix)

        ts = datetime.datetime.fromisoformat(rec["ts_local"][:19]).strftime("%Y%m%d_%H%M%S")
        old_path = Path(old_name)
        ext = old_path.suffix

        if rec["source"] == "camera":
            num = extract_shutter_suffix(old_path.stem)
            base_stem = f"{ts}_{title}_{num}" if num else f"{ts}_{title}"
        else:
            base_stem = f"{ts}_{title}"

        final_stem = base_stem
        if (final_stem + ext).lower() in used_lower:
            seq = 2
            while (f"{base_stem}_{seq:02d}" + ext).lower() in used_lower:
                seq += 1
            final_stem = f"{base_stem}_{seq:02d}"
        used_lower.add((final_stem + ext).lower())

        plan.append({
            "old": old_name,
            "new": final_stem + ext,
            "caption": cap,
            "title": title,
            "loc_override": loc,
            "gid": gid_str,
            "source": rec["source"],
            "kind": rec["kind"],
        })

        # Lockstep RAW pairing
        for raw_name in rec.get("paired_raws", []):
            if raw_name not in disk_files:
                raise RuntimeError(f"Paired RAW missing on disk: {raw_name}")
            raw_ext = Path(raw_name).suffix
            raw_new = final_stem + raw_ext
            if raw_new.lower() in used_lower:
                raise RuntimeError(f"Paired RAW target collision: {raw_new}")
            used_lower.add(raw_new.lower())
            plan.append({
                "old": raw_name,
                "new": raw_new,
                "caption": "",
                "title": "",
                "loc_override": "",
                "gid": gid_str,
                "source": rec["source"],
                "kind": "raw",
            })

    # Safety assertions
    plan_olds = {p["old"].lower() for p in plan}
    plan_news = {p["new"].lower() for p in plan}
    assert len(plan_olds) == len(plan), "Duplicate source file in plan!"
    assert len(plan_news) == len(plan), "Target collision detected!"

    max_len = max((len(str(root / p["new"])) for p in plan), default=0)
    print(f"Planned renames: {len(plan)} | Max full path length: {max_len} (limit {args.max_path_len})")
    if max_len >= args.max_path_len:
        longest = max(plan, key=lambda p: len(str(root / p["new"])))
        raise RuntimeError(f"Path exceeds max_path_len ({max_len}): {longest['new']}")

    # Print sample preview
    step = max(1, len(plan) // 15)
    print("\nSample rename preview:")
    for p in plan[::step][:15]:
        print(f"  {p['old']}  -->  {p['new']}")

    plan_path = work / "rename_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved dry-run plan to {plan_path}")

    if not args.apply:
        print("Dry-run complete (no files renamed). Re-run with --apply to execute.")
        return

    # 2-phase safe rename whenever old & new sets intersect (case-insensitive for Windows/macOS)
    overlap = plan_olds & plan_news
    unchanged = {p["old"].lower() for p in plan if p["old"].lower() == p["new"].lower()}
    active_plan = [p for p in plan if p["old"] != p["new"]]

    if overlap - unchanged:
        print(f"Detected {len(overlap - unchanged)} overlapping targets; executing 2-phase atomic rename...")
        temp_pairs = []
        for i, p in enumerate(active_plan):
            tname = f"__curator_tmp_{i:06d}__{Path(p['old']).suffix}"
            os.rename(root / p["old"], root / tname)
            temp_pairs.append((tname, p["new"]))
        for tname, new_name in temp_pairs:
            os.rename(root / tname, root / new_name)
    else:
        for p in active_plan:
            os.rename(root / p["old"], root / p["new"])

    log_path = work / "rename_executed_log.json"
    log_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    # Post-flight RAW pairing verification
    after = sorted(p.name for p in root.iterdir() if p.is_file())
    photo_stems = {Path(f).stem.lower() for f in after if Path(f).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}}
    raw_stems = {Path(f).stem.lower() for f in after if Path(f).suffix.lower() in {".cr3", ".cr2", ".arw", ".nef", ".dng", ".raf", ".orf", ".rw2", ".pef"}}
    orphan_raws = raw_stems - photo_stems

    print(f"\nSUCCESS: Renamed {len(active_plan)} files (total tracked: {len(plan)}).")
    print(f"Post-flight root files: {len(after)} | Orphan RAW stems: {len(orphan_raws)}")
    print(f"Rollback log saved to: {log_path}")


if __name__ == "__main__":
    main()
