#!/usr/bin/env python3
"""Extract Texture2D images from a permitted VRCW bundle as individual PNG files."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import UnityPy


def safe_name(value: object) -> str:
    name = str(value or "unnamed")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return (name[:80] or "unnamed")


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

    manifest = []
    extracted = 0
    skipped = 0
    texture_objects = [obj for obj in env.objects
                       if getattr(getattr(obj, "type", None), "name", "") == "Texture2D"]
    print(f"Texture2D objects found: {len(texture_objects)}")

    for index, obj in enumerate(texture_objects, start=1):
        path_id = getattr(obj, "path_id", index)
        try:
            texture = obj.read()
            image = getattr(texture, "image", None)
            if image is None:
                skipped += 1
                print(f"SKIP path_id={path_id}: no decoded image")
                continue

            filename = f"texture_{index:04d}_path{path_id}_{safe_name(getattr(texture, 'm_Name', ''))}.png"
            output_path = args.output_dir / filename
            image.save(output_path, format="PNG")
            width, height = image.size
            manifest.append({
                "file": filename,
                "path_id": int(path_id),
                "name": str(getattr(texture, "m_Name", "") or ""),
                "width": width,
                "height": height,
                "bytes": output_path.stat().st_size,
            })
            extracted += 1
            if extracted % 50 == 0:
                print(f"Extracted {extracted} textures...")
        except Exception as exc:
            skipped += 1
            print(f"SKIP path_id={path_id}: {type(exc).__name__}: {exc}")

    manifest_path = args.output_dir / "textures-manifest.json"
    manifest_path.write_text(
        json.dumps({
            "source_file": args.input.name,
            "texture2d_objects": len(texture_objects),
            "extracted_pngs": extracted,
            "skipped": skipped,
            "textures": manifest,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Done: extracted={extracted}, skipped={skipped}")
    print(f"Manifest: {manifest_path}")
    if extracted == 0:
        raise SystemExit("No textures were successfully extracted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
