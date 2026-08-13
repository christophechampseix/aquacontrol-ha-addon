"""Lightweight, non-silent update check for the bridge GUI.

Design goals (deliberately simple):

- No new runtime dependency: uses the standard library's ``urllib``
  instead of e.g. ``requests``.
- Never silent, never automatic: this module only ever *detects* that a
  newer version exists and hands back that fact. It never downloads or
  replaces any file by itself - the GUI shows a small notice with a link,
  and the user decides whether and when to reinstall. A self-replacing
  updater would be risky to ship without being able to test the
  file-replacement-while-running behaviour on a real Windows machine.
- Never fatal: any network hiccup, DNS failure, timeout, or unexpected
  response is swallowed and treated as "no update available". Checking
  for updates must never crash the app or block the device sync that is
  the bridge's actual job.

The manifest itself is a tiny static JSON file hosted alongside the
downloadable zip on the AquaControl website, e.g.::

    {
      "version": "1.3.0",
      "download_url": "https://aquacontrol.champseix.be/downloads/aquacontrol-bridge-windows.zip",
      "notes": "Systeemvak-integratie, automatische updatecontrole en een nieuwe look."
    }
"""

from __future__ import annotations

import json
import logging
import urllib.request
from dataclasses import dataclass

_LOGGER = logging.getLogger("aquacontrol_bridge")

VERSION_MANIFEST_URL = "https://aquacontrol.champseix.be/downloads/bridge-version.json"
REQUEST_TIMEOUT_SECONDS = 6


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    download_url: str
    notes: str = ""


def _parse_version(value: str) -> tuple[int, ...]:
    """Turns "1.10.2" into (1, 10, 2) so versions compare numerically, not
    lexicographically (otherwise "1.9.0" would incorrectly look newer than
    "1.10.0")."""
    parts: list[int] = []
    for chunk in value.strip().split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def check_for_update(current_version: str) -> UpdateInfo | None:
    """Returns update info if a newer version is published, else ``None``.

    Safe to call from a background thread; performs a single small HTTPS
    request and returns quickly (or after the timeout).
    """
    try:
        request = urllib.request.Request(
            VERSION_MANIFEST_URL,
            headers={"User-Agent": f"AquaControlBridge/{current_version}"},
        )
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
        data = json.loads(raw)

        latest_version = str(data.get("version", "")).strip()
        download_url = str(data.get("download_url", "")).strip()
        notes = str(data.get("notes", "")).strip()
        if not latest_version or not download_url:
            return None

        if _parse_version(latest_version) > _parse_version(current_version):
            return UpdateInfo(version=latest_version, download_url=download_url, notes=notes)
        return None
    except Exception:  # noqa: BLE001 - a failed update check must never surface as an error
        _LOGGER.debug("Controle op updates is mislukt (niet kritiek)", exc_info=True)
        return None
