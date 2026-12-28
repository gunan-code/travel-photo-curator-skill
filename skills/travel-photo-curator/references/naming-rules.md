# Full-Resolution Visual Naming Rules & Best Practices

This reference codifies the exact inspection, OCR, consistency, and filename rules for Module A.

## 1. Visual Inspection Standards

- **Full-resolution only**: Read each representative original image directly (`read_file` on the photo or on the native-resolution video keyframe). Never rely on downscaled multi-tile contact sheets for final naming — tiny 300px thumbnails hide park monuments, mall signs, drink labels, and museum plaques, and cause severe misidentifications.
- **Batch sizing for sharp attention**: Keep each visual inspection subagent to **~60–70 items** (~7–10 images read in parallel per turn). Larger batches degrade attention and risk context overflow on high-megapixel JPEGs.
- **Crop when tiny text matters**: If a museum exhibit label, plaque, street sign, or receipt is small inside a wide shot, crop the text region into a temporary file in `<work_dir>` and inspect the crop rather than guessing.
- **Video keyframe honesty**: If a video keyframe happens to be blurry ground, pocket/shoe motion, or occluded lens, describe it factually (`模糊地面与鞋尖`) instead of guessing from surrounding photos.

## 2. Reading Visible Text & Web Verification

Actively look for and preserve real readable specifics:

- **Landmarks, parks, temples & malls**: Read entrance monuments, stone steles, plaques, and building facades (e.g., `西湖断桥残雪石碑`, `清华大学西校门`, `万象城中庭`). Watch out for similar-looking names or adjacent road-name GPS drift!
- **Transit & travel clues**: Flight numbers, boarding passes, aircraft liveries/registrations, train numbers & destination waterboards (`G/D/C/Z/T/K`), subway line numbers & station signs, bus numbers.
- **Food, drinks & retail brands**: Read cup labels, bags, menus, and storefront signs completely (e.g., brand + drink name rather than generic `奶茶` or `咖啡`). Look carefully at real ingredients (e.g., fried chicken leg vs pork chop, noodles vs rice).
- **Museum artifacts & artworks**: Read visible exhibit placards (dynasty, material, official title, artist). When a famous artifact or partially readable placard appears, use **web search** to confirm the official full name (e.g., `西周晋侯鸟尊`, `长信宫灯`, `明孝端皇后九龙九凤冠`). If an artifact cannot be verified with high confidence, write an accurate visual description — **never fabricate dynasties, artists, or titles**.

## 3. Strict Same-Subject Consistency (Anti-Hallucination)

- **Do NOT enforce artificial uniqueness across consecutive shots.**
- When consecutive photos show the **exact same subject** (the same bowl of food from slightly shifted angles, the same drink cup, the same exhibit under slightly different framing, the same storefront taken seconds apart), assign them the **EXACT SAME `caption`**.
- Distinction is already handled cleanly by second-level timestamps (`HHMMSS`), same-second sequence suffixes (`_02`, `_03`), or camera shutter numbers (`_1024`).

## 4. `loc_override` Schema

Each batch outputs `<work_dir>/hd_captions/chunk_XX.json` mapping zero-padded 4-digit `gid` strings to:

```json
{
  "0042": {
    "caption": "具体而准确的完整中文描述",
    "loc_override": ""
  }
}
```

- Set `loc_override` to `"城市_准确地点"` ONLY when the image visually proves a more specific or corrected landmark/park/mall/museum/station name than the geocoded hint.
- Leave `loc_override` as `""` when the reference location is already accurate or irrelevant (e.g., indoor takeout food).
- Never prepend `loc_override` onto food, drinks, receipts, merchandise, or captions that already name another landmark (to prevent conflicting strings like `A商场B大剧院夕照`).

## 5. Filename Format & Sanitization

- **Default format** (no forced `城市_地点_` middle prefix, no artificial 8-char cap):
  - Phone / standalone photo or video: `YYYYMMDD_HHMMSS_具体内容.ext` (same-second collision adds `_02`, `_03`)
  - Dedicated camera photo / paired RAW / video: `YYYYMMDD_HHMMSS_具体内容_原编号.ext`
- If the user explicitly requests a `城市_地点_` prefix, pass `--include-location-prefix` to `apply_rename.py`.
- **Character sanitization**:
  - Keep Simplified Chinese, ASCII letters/digits for real brand/flight/train/model/line codes (`CA1234`, `G101`, `LV`, `4号线`).
  - Strip all whitespace, punctuation, underscores, and filesystem-illegal characters (`\ / : * ? " < > |`).
  - Keep `caption` naturally readable (generally 3–26 chars) and verify full path length `< 240` chars for Windows `MAX_PATH` safety.
- **RAW+JPG lockstep**: Every paired RAW file MUST inherit the exact final stem of its paired JPG (preserving original extension casing).
