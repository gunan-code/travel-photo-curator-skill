#!/usr/bin/env python3
"""Losslessly roll back a batch photo/video rename using rename_executed_log.json."""

import argparse
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Roll back renamed files using a rename_executed_log.json file.")
    parser.add_argument("--dir", required=True, help="Target photo/video directory")
    parser.add_argument("--log", required=True, help="Path to rename_executed_log.json")
    parser.add_argument("--apply", action="store_true", help="Actually restore original filenames (omit for dry-run)")
    args = parser.parse_args()

    root = Path(args.dir).resolve()
    log = json.loads(Path(args.log).resolve().read_text(encoding="utf-8"))

    missing = [p["new"] for p in log if not (root / p["new"]).exists()]
    if missing:
        print(f"ERROR: {len(missing)} renamed files not found on disk (sample: {missing[:5]})", file=sys.stderr)
        sys.exit(1)

    active = [p for p in log if p["old"] != p["new"]]
    print(f"Rollback plan: {len(active)} files will be restored to their previous filenames.")
    for p in active[:10]:
        print(f"  {p['new']}  -->  {p['old']}")

    if not args.apply:
        print("Dry-run complete. Re-run with --apply to restore files.")
        return

    new_set = {p["new"].lower() for p in active}
    old_set = {p["old"].lower() for p in active}
    if new_set & old_set:
        temp_pairs = []
        for i, p in enumerate(active):
            tname = f"__rollback_tmp_{i:06d}__{Path(p['new']).suffix}"
            os.rename(root / p["new"], root / tname)
            temp_pairs.append((tname, p["old"]))
        for tname, old_name in temp_pairs:
            os.rename(root / tname, root / old_name)
    else:
        for p in active:
            os.rename(root / p["new"], root / p["old"])

    print(f"SUCCESS: Restored {len(active)} files cleanly.")


if __name__ == "__main__":
    main()
