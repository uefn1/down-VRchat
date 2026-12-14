#!/usr/bin/env python3
"""Fetch public VRChat world metadata and explicitly authorized Unity packages.

This tool uses VRChat's public API endpoints only. It does not bypass access
controls, decrypt protected content, or attempt to fetch packages for arbitrary
third-party worlds. Package downloads are restricted to the opt-in allowlist in
config/authorized_worlds.txt.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_BASE = "https://api.vrchat.cloud/api/1"
ROOT = Path(__file__).resolve().parents[1]
WORLD_LIST = ROOT / "config" / "worlds.txt"
AUTHORIZED_LIST = ROOT / "config" / "authorized_worlds.txt"
OUTPUT = ROOT / "output"
USER_AGENT = "uefn1-down-VRchat/1.0 (+https://github.com/uefn1/down-VRchat)"


def read_ids(path: Path) -> list[str]:
    if not path.exists():
        return []
    ids: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        value = raw.split("#", 1)[0].strip()
        if value:
            if not re.fullmatch(r"wrld_[A-Za-z0-9-]+", value):
                print(f"[WARN] Ignoring invalid world ID in {path.name}: {value}")
                continue
            if value not in ids:
                ids.append(value)
    return ids


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


def api_key(session: requests.Session) -> str:
    response = session.get(f"{API_BASE}/config", timeout=30)
    response.raise_for_status()
    key = response.json().get("clientApiKey")
    if not key:
        raise RuntimeError("VRChat config response did not contain clientApiKey")
    return str(key)


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return cleaned[:120] or "world"


def save_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def download_thumbnail(session: requests.Session, url: str, destination: Path) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        print(f"[WARN] Skipping non-HTTPS thumbnail URL: {url}")
        return False
    try:
        response = session.get(url, timeout=(15, 90), stream=True)
        response.raise_for_status()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as handle:
            for chunk in response.iter_content(1024 * 128):
                if chunk:
                    handle.write(chunk)
        return True
    except requests.RequestException as exc:
        print(f"[WARN] Thumbnail download failed: {exc}")
        return False


def download_package(session: requests.Session, package: dict, folder: Path) -> bool:
    url = package.get("url")
    if not isinstance(url, str) or not url:
        print("[INFO] API did not expose a package URL for this package; skipping.")
        return False
    if urlparse(url).scheme != "https":
        print("[WARN] Skipping package URL that is not HTTPS.")
        return False

    platform = safe_filename(str(package.get("platform", "unknown")))
    version = safe_filename(str(package.get("version", "unknown")))
    destination = folder / f"{platform}-{version}.unitypackage"
    try:
        response = session.get(url, timeout=(20, 180), stream=True)
        response.raise_for_status()
        folder.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as handle:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    handle.write(chunk)
        if destination.stat().st_size == 0:
            destination.unlink(missing_ok=True)
            raise RuntimeError("Downloaded package was empty")
        print(f"[OK] Package saved: {destination}")
        return True
    except (requests.RequestException, OSError, RuntimeError) as exc:
        destination.unlink(missing_ok=True)
        print(f"[WARN] Package download failed: {exc}")
        return False


def main() -> int:
    world_ids = read_ids(WORLD_LIST)
    if not world_ids:
        print("config/worlds.txt contains no valid world IDs.", file=sys.stderr)
        return 2

    include_assets = os.getenv("INCLUDE_AUTHORIZED_ASSETS", "true").lower() == "true"
    authorized_ids = set(read_ids(AUTHORIZED_LIST)) if include_assets else set()
    session = make_session()
    key = api_key(session)
    OUTPUT.mkdir(parents=True, exist_ok=True)

    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "VRChat public API",
        "worlds": [],
    }
    errors = 0

    for index, world_id in enumerate(world_ids, start=1):
        print(f"[{index}/{len(world_ids)}] Fetching {world_id}")
        try:
            response = session.get(
                f"{API_BASE}/worlds/{world_id}",
                params={"apiKey": key},
                timeout=30,
            )
            response.raise_for_status()
            world = response.json()
            world_dir = OUTPUT / safe_filename(world_id)
            save_json(world_dir / "world.json", world)

            image_url = world.get("imageUrl") or world.get("thumbnailImageUrl")
            if isinstance(image_url, str) and image_url:
                download_thumbnail(session, image_url, world_dir / "thumbnail")

            raw_packages = world.get("unityPackages")
            packages = raw_packages if isinstance(raw_packages, list) else []
            package_urls_available = sum(
                1 for package in packages
                if isinstance(package, dict)
                and isinstance(package.get("url"), str)
                and bool(package.get("url"))
            )
            print(
                f"[INFO] Package diagnostics for {world_id}: "
                f"unityPackages_present={isinstance(raw_packages, list)}, "
                f"packages_advertised={len(packages)}, "
                f"package_urls_available={package_urls_available}"
            )
            downloaded = 0
            if world_id in authorized_ids:
                for package in packages:
                    if isinstance(package, dict) and download_package(
                        session, package, world_dir / "packages"
                    ):
                        downloaded += 1
            else:
                print("[INFO] Metadata only: world ID is not in authorized_worlds.txt.")

            if world_id not in authorized_ids:
                skip_reason = "not_in_authorized_allowlist"
            elif not packages:
                skip_reason = "api_returned_no_unity_packages"
            elif package_urls_available == 0:
                skip_reason = "api_returned_packages_without_download_urls"
            elif downloaded == 0:
                skip_reason = "package_download_attempts_failed_or_were_skipped"
            else:
                skip_reason = None

            summary["worlds"].append({
                "id": world_id,
                "name": world.get("name"),
                "authorName": world.get("authorName"),
                "metadata": "downloaded",
                "packages_downloaded": downloaded,
                "packages_advertised": len(packages),
                "package_urls_available": package_urls_available,
                "package_skip_reason": skip_reason,
                "package_download_policy": (
                    "authorized_allowlist" if world_id in authorized_ids else "metadata_only"
                ),
            })
        except (requests.RequestException, ValueError, OSError, RuntimeError) as exc:
            errors += 1
            print(f"[ERROR] {world_id}: {exc}")
            summary["worlds"].append({"id": world_id, "error": str(exc)})

    save_json(OUTPUT / "summary.json", summary)
    print(f"Finished: {len(world_ids) - errors} succeeded, {errors} failed.")
    return 1 if errors == len(world_ids) else 0


if __name__ == "__main__":
    raise SystemExit(main())
