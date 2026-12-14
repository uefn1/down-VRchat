#!/usr/bin/env python3
"""Create a structural inventory of a VRCW bundle.

This intentionally reports metadata only. It does not export meshes, textures,
audio, scripts, shaders, or other world content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import UnityPy


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    source = args.input
    if not source.is_file() or source.stat().st_size == 0:
        raise SystemExit(f"Input file is missing or empty: {source}")

    args.output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading Unity bundle: {source.name} ({source.stat().st_size:,} bytes)")
    env = UnityPy.load(str(source))

    type_counts: Counter[str] = Counter()
    texture_dimensions: Counter[str] = Counter()
    object_count = 0
    metadata_warnings: list[str] = []

    for obj in env.objects:
        object_count += 1
        type_name = getattr(getattr(obj, "type", None), "name", "Unknown")
        type_counts[type_name] += 1

        # Read only dimensions, never decode or export image pixels.
        if type_name in {"Texture2D", "Sprite"}:
            try:
                data = obj.parse_as_object()
                width = getattr(data, "m_Width", None)
                height = getattr(data, "m_Height", None)
                if isinstance(width, int) and isinstance(height, int):
                    texture_dimensions[f"{width}x{height}"] += 1
            except Exception as exc:  # Continue inventory if one object is malformed.
                metadata_warnings.append(
                    f"{type_name} metadata could not be read: {type(exc).__name__}"
                )

    serialized_files = []
    for internal_name, asset_file in getattr(env, "files", {}).items():
        unity_version = getattr(asset_file, "unity_version", None)
        serialized_files.append({
            "internal_name": str(internal_name),
            "unity_version": str(unity_version) if unity_version else None,
            "container_entries": len(getattr(asset_file, "container", {}) or {}),
        })

    report = {
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "input": {
            "filename": source.name,
            "size_bytes": source.stat().st_size,
            "sha256": sha256_file(source),
        },
        "tool": {
            "name": "UnityPy",
            "version": getattr(UnityPy, "__version__", "unknown"),
            "python": platform.python_version(),
        },
        "summary": {
            "object_count": object_count,
            "internal_file_count": len(serialized_files),
            "object_type_counts": dict(sorted(type_counts.items())),
            "texture_and_sprite_dimensions": dict(sorted(texture_dimensions.items())),
        },
        "internal_files": serialized_files,
        "warnings": sorted(set(metadata_warnings)),
        "scope": (
            "Structural metadata inventory only. No meshes, textures, audio, scripts, "
            "shaders, or other world content were exported."
        ),
    }

    json_path = args.output_dir / "report.json"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# VRCW structural analysis",
        "",
        f"- File: `{source.name}`",
        f"- Size: {source.stat().st_size:,} bytes",
        f"- SHA-256: `{report['input']['sha256']}`",
        f"- UnityPy: {report['tool']['version']}",
        f"- Objects: {object_count:,}",
        f"- Internal files: {len(serialized_files):,}",
        "",
        "## Object types",
        "",
        "| Type | Count |",
        "|---|---:|",
    ]
    lines.extend(
        f"| {name} | {count:,} |"
        for name, count in sorted(type_counts.items())
    )
    lines.extend(["", "## Texture / sprite dimensions", "", "| Dimensions | Count |", "|---|---:|"])
    lines.extend(
        f"| {dimensions} | {count:,} |"
        for dimensions, count in sorted(texture_dimensions.items())
    )
    lines.extend([
        "",
        "## Internal Unity files",
        "",
        "| Internal file | Unity version | Container entries |",
        "|---|---|---:|",
    ])
    lines.extend(
        f"| {item['internal_name']} | {item['unity_version'] or 'unknown'} | "
        f"{item['container_entries']:,} |"
        for item in serialized_files
    )
    if metadata_warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in sorted(set(metadata_warnings)))
    lines.extend(["", "## Scope", "", report["scope"], ""])

    markdown_path = args.output_dir / "report.md"
    markdown_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"Analysis complete: {json_path} and {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
