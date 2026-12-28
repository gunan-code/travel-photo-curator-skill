---
name: travel-photo-curator
description: >-
  Organize, rename, analyze, and summarize travel photo and video albums with
  full-resolution visual inspection, RAW+JPG pairing, GPS trajectory/transit
  reconstruction, expense-bill cross-checking, and travelogue writing. Use when
  the user asks to rename photos or videos in a folder based on actual visual
  content and location metadata, undo a batch photo rename, reconstruct travel
  routes and transportation modes from album GPS/step counts/bills, or write a
  trip summary or long-form travelogue from a photo library.
---

# Travel Photo Curator

A three-module workflow for curating travel photo and video libraries safely and accurately:

1. **Module A — Full-Resolution Visual Naming** (Core): Rename every raw photo, paired RAW file, and video based on real full-resolution visual inspection, OCR of visible text/signs/brands/museum labels, web verification for unfamiliar exhibits, and strict burst consistency — with dry-run validation and one-command rollback.
2. **Module B — Trajectory, Transit & Bill Forensics** (On Request): Reconstruct intercity transport, accommodation anchors, daily transit modes, and walking mileage from GPS tracks, visual transit clues, step counts, and optional spending bills.
3. **Module C — Travelogue & Trip Summary** (On Request): Turn the curated album timeline into a vivid short summary or detailed day-by-day literary travelogue.

Read only the reference files needed for the requested module(s):
- Naming details & anti-hallucination rules: [references/naming-rules.md](./references/naming-rules.md)
- Trajectory, transit & bill analysis guide: [references/trajectory-and-bill.md](./references/trajectory-and-bill.md)
- Travelogue writing guide: [references/travelogue-guide.md](./references/travelogue-guide.md)

---

## Global Safety Rules

- **Scope**: By default, operate ONLY on root-level media files in the target folder. Leave already-curated subdirectories untouched unless the user explicitly asks to include them.
- **Keep the album clean**: Store all intermediate metadata, keyframes, chunk manifests, captions, and rollback logs in an external working directory (e.g., conversation scratch directory or OS temp/work folder), NEVER inside the user's photo folder.
- **RAW pairing invariant**: Paired RAW files (`.CR3`, `.CR2`, `.ARW`, `.NEF`, `.DNG`, `.RAF`, `.ORF`, `.RW2`, `.PEF`) MUST always share the exact same filename stem as their paired `.JPG`/`.JPEG`. Verify `orphan_raw == 0` before and after renaming.
- **Never trust low-resolution thumbnails**: Do NOT name photos from tiny contact-sheet thumbnails where signs, plaques, brand cups, or museum labels become unreadable.
- **Dry-run first + reversible log**: Always run [scripts/apply_rename.py](./scripts/apply_rename.py) in dry-run mode first, verify zero collisions, zero missing items, and safe full path length (`< 240` chars on Windows), then execute with `--apply`. Save the rollback log so [scripts/rollback_rename.py](./scripts/rollback_rename.py) can restore every file losslessly.

---

## Module A: Full-Resolution Visual Naming

Follow [references/naming-rules.md](./references/naming-rules.md) closely during inspection.

### Step 1: Scan Metadata & Check Device Clocks

Run [scripts/scan_metadata.py](./scripts/scan_metadata.py):

```bash
python <skill_dir>/scripts/scan_metadata.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --tz-offset 8
```

Check the output summary for:
- Total photos, paired RAWs, orphan RAWs, and videos;
- GPS coverage by device/source;
- Multi-device clock drift (e.g., camera clock faster/slower than phone clock) — report any drift to the user without silently altering EXIF timestamps;
- Report file counts to the user if the library is large (> 200 unique items) before starting large parallel visual batches.

### Step 2: Optional Reference Reverse Geocoding

If GPS points exist and location context helps orient inspection, run [scripts/geocode_clusters.py](./scripts/geocode_clusters.py):

```bash
python <skill_dir>/scripts/geocode_clusters.py \
  --work-dir "<work_dir>" \
  --radius-m 350 \
  --lang zh-CN
```

Treat geocoded labels strictly as **auxiliary hints**, never as ground truth (road names often mislabel adjacent parks, malls, universities, or museums).

### Step 3: Extract HD Video Keyframes & Group Strict Bursts

Run [scripts/prepare_hd_chunks.py](./scripts/prepare_hd_chunks.py):

```bash
python <skill_dir>/scripts/prepare_hd_chunks.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --chunk-size 65
```

This extracts **native-resolution** keyframes for every video, groups strictly near-identical bursts (same media type, device, aspect ratio, short time gap, high dHash + HSV histogram similarity) without merging distinct subjects, and splits representative full-res paths into `chunks/chunk_XX.json`.

### Step 4: Inspect Full-Resolution Originals in Parallel

Dispatch parallel subagents (in waves of up to ~10 at a time, ~60–70 items per subagent, reading 8–10 original files directly per turn) to inspect every `path` in `chunks/chunk_XX.json` and save validated JSON to `<work_dir>/hd_captions/chunk_XX.json`:

```json
{
  "0000": {
    "caption": "西湖断桥残雪石碑",
    "loc_override": "杭州_西湖断桥"
  }
}
```

Key requirements (full rules in [references/naming-rules.md](./references/naming-rules.md)):
1. Read **actual full-resolution originals** (and zoomed crops if tiny plaques/labels need verification).
2. Read all visible text: park monuments, plaques, mall/shop logos, drink cup labels, boarding passes, train/subway signs, museum exhibit labels, artwork signatures.
3. Use web search to confirm official names of unfamiliar museum artifacts, artworks, or landmarks. Never guess unreadable text or unknown dynasties/titles.
4. **Strict burst consistency**: Consecutive shots of the SAME dish, drink, exhibit, sign, or viewpoint MUST receive the **exact same `caption`**. Never fabricate variety.
5. **No artificial length cap and no rigid `城市_地点_` middle prefix** (unless the user asks for one): write complete, natural factual descriptions (`YYYYMMDD_HHMMSS_具体内容[_原编号].ext`).

### Step 5: Dry-Run Audit & Atomic Rename

1. Run dry-run audit first:

```bash
python <skill_dir>/scripts/apply_rename.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>"
```

2. Inspect the audit summary: verify `missing == 0`, `extra == 0`, `empty == 0`, no awkward landmark prefix clashes, `max_path_len < 240`, and sample filenames across the timeline.
3. Apply atomic rename (automatically uses 2-phase temp rename if any old/new names overlap):

```bash
python <skill_dir>/scripts/apply_rename.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --apply
```

4. Report post-flight totals (`total`, `photos`, `raws`, `videos`, `orphan_raw=0`), notable OCR/artifact highlights, any detected camera clock drift, and the exact rollback log path.

### Rollback (If Ever Needed)

```bash
python <skill_dir>/scripts/rollback_rename.py \
  --dir "<photo_dir>" \
  --log "<work_dir>/rename_executed_log.json" \
  --apply
```

Omit `--apply` to preview the rollback plan first.

---

## Module B: Trajectory, Transit & Bill Forensics

When the user asks to reconstruct routes, daily transport modes, walking distance/step-count reconciliation, or cross-check against a spending bill:

1. Read [references/trajectory-and-bill.md](./references/trajectory-and-bill.md).
2. Run [scripts/analyze_journey.py](./scripts/analyze_journey.py):

```bash
python <skill_dir>/scripts/analyze_journey.py \
  --work-dir "<work_dir>" \
  --tz-offset 8
```

3. Combine `journey_analysis.txt` (GPS speed legs, filtered GPS glitches, extracted transit-clue photos, accommodation anchors) with real-world timetable/metro checks via web search.
4. If the user provides a spending bill later, cross-check every flight, train, metro pass (e.g., 24h / 168h passes), bus, and taxi leg against the GPS timeline and score predictions transparently.

---

## Module C: Travelogue & Trip Summary

When the user asks for a short summary, social-media post, or long-form day-by-day travelogue:

1. Read [references/travelogue-guide.md](./references/travelogue-guide.md).
2. Extract chronological visual highlights from `<work_dir>/rename_executed_log.json` (or `metadata.json` + `hd_captions/`).
3. Respect any exclusions the user sets (e.g., omitting expenses, coupons, or private accommodation details) and ground every paragraph in real observed moments rather than generic travel clichés.
