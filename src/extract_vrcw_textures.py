#!/usr/bin/env python3
"""Extract Texture2D pixel buffers from a VRCW for the Go PNG encoder."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
import UnityPy

def safe_name(value: object) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "unnamed"))
    return name.strip("._-")[:80] or "unnamed"

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if not args.input.is_file() or args.input.stat().st_size == 0:
        raise SystemExit(f"Input file is missing or empty: {args.input}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Loading bundle: {args.input.name} ({args.input.stat().st_size:,} bytes)")
    env = UnityPy.load(str(args.input))
    objects = [o for o in env.objects if getattr(getattr(o, "type", None), "name", "") == "Texture2D"]
    print(f"Texture2D objects found: {len(objects)}")
    jobs, skipped = [], 0
    for index, obj in enumerate(objects, 1):
        path_id = getattr(obj, "path_id", index)
        try:
            texture = obj.read()
            image = getattr(texture, "image", None)
            if image is None:
                raise ValueError("UnityPy returned no decoded image")
            rgba = image.convert("RGBA")
            width, height = rgba.size
            stem = f"texture_{index:04d}_path{path_id}_{safe_name(getattr(texture, 'm_Name', ''))}"
            raw_file = stem + ".rgba"
            (args.output_dir / raw_file).write_bytes(rgba.tobytes())
            jobs.append({"raw_file": raw_file, "png_file": stem + ".png",
                         "path_id": int(path_id), "name": str(getattr(texture, "m_Name", "") or ""),
                         "width": width, "height": height})
            if len(jobs) % 50 == 0:
                print(f"Extracted pixel buffers: {len(jobs)}")
        except Exception as exc:
            skipped += 1
            print(f"SKIP path_id={path_id}: {type(exc).__name__}: {exc}")
    (args.output_dir / "texture-jobs.json").write_text(
        json.dumps({"source_file": args.input.name, "texture2d_objects": len(objects),
                    "extraction_skipped": skipped, "jobs": jobs}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Pixel buffers ready: {len(jobs)}, skipped: {skipped}")
    if not jobs:
        raise SystemExit("No textures were successfully decoded.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
