"""Configuration for the AquaControl EHEIM bridge.

Two ways to configure the bridge, tried in this order:

1. A JSON settings file written by the Windows GUI wizard
   (aquacontrol_bridge.gui) - lives in the per-user app-data folder, see
   config_file_path(). This is what non-technical users go through: they
   only ever fill in their AquaControl email/password and (optionally) the
   hub hostname in a small window.
2. Environment variables / a .env file - for the Docker/systemd/CLI path
   documented in README.md, aimed at technically inclined users.

The Supabase project URL and publishable (anon) key are baked in as
defaults below: they are not secrets (the same values already ship inside
AquaControl's own browser bundle, protected purely by Postgres row-level
security), so a non-technical user is never asked for them.

Privacy / GDPR note (see PRIVACY.md for the full text): the AquaControl
password is the one piece of personal data handled here that needs real
protection. It is NEVER written to config.json in plain text. Instead it is
stored through the `keyring` library, which on Windows uses Windows
Credential Manager (secured per-user via DPAPI), on macOS the Keychain, and
on Linux the desktop Secret Service - the same mechanism browsers and other
professional apps use for saved passwords. config.json only ever contains
the email address and non-secret settings.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import keyring
import keyring.errors
from dotenv import load_dotenv

load_dotenv()

_LOGGER = logging.getLogger("aquacontrol_bridge")

DEFAULT_SUPABASE_URL = "https://qqyofzzymgnvbsvcriaw.supabase.co"
DEFAULT_SUPABASE_ANON_KEY = "sb_publishable_4RQYjCwlMohjKgfe8CrceQ_JYGBKy1U"
DEFAULT_EHEIM_HUB_HOST = "eheimdigital.local"
APP_NAME = "AquaControlBridge"

# Service name under which the password is stored in the OS credential store.
# The email address is used as the "username" for that entry, so switching
# accounts on the same machine does not overwrite an unrelated saved password.
_KEYRING_SERVICE = "AquaControlBridge"


def config_dir() -> Path:
    """Per-user folder to store the GUI's settings file in."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home())
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_file_path() -> Path:
    return config_dir() / "config.json"


@dataclass(frozen=True)
class BridgeConfig:
    supabase_url: str
    supabase_anon_key: str
    aquacontrol_email: str
    aquacontrol_password: str
    eheim_hub_host: str
    poll_interval_seconds: float
    command_interval_seconds: float
    autostart_enabled: bool = False
    start_minimized: bool = False


# -- Password storage (OS credential manager, never plain text) -------------


def _get_stored_password(email: str) -> str:
    if not email:
        return ""
    try:
        return keyring.get_password(_KEYRING_SERVICE, email) or ""
    except keyring.errors.KeyringError:
        _LOGGER.warning(
            "Kon geen wachtwoord ophalen uit de systeem-sleutelhanger (Windows Credential "
            "Manager). Mogelijk is deze niet beschikbaar op dit systeem."
        )
        return ""


def _set_stored_password(email: str, password: str) -> None:
    try:
        keyring.set_password(_KEYRING_SERVICE, email, password)
    except keyring.errors.KeyringError:
        _LOGGER.warning(
            "Kon het wachtwoord niet veilig opslaan in de systeem-sleutelhanger. "
            "Het wachtwoord wordt enkel in het geheugen van deze sessie gebruikt."
        )


def _delete_stored_password(email: str) -> None:
    if not email:
        return
    try:
        keyring.delete_password(_KEYRING_SERVICE, email)
    except keyring.errors.KeyringError:
        pass  # nothing stored, or backend unavailable - nothing to clean up


# -- JSON settings file (no secrets) -----------------------------------------


def read_json_config() -> dict | None:
    path = config_file_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_json_config(data: dict) -> None:
    # Defence in depth: even if a caller accidentally includes the password,
    # never let it reach disk in plain text.
    data = {k: v for k, v in data.items() if k != "aquacontrol_password"}
    config_file_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def config_from_json(data: dict) -> BridgeConfig:
    email = data.get("aquacontrol_email", "")
    password = _get_stored_password(email)

    legacy_password = data.get("aquacontrol_password", "")
    if not password and legacy_password:
        # Migrating a config.json written by an older version of the bridge
        # that still stored the password in plain text: move it into the
        # secure credential store and strip it from the file on next save.
        _LOGGER.info("Wachtwoord wordt verplaatst naar de beveiligde systeem-sleutelhanger...")
        _set_stored_password(email, legacy_password)
        password = legacy_password
        write_json_config(data)

    return BridgeConfig(
        supabase_url=data.get("supabase_url") or DEFAULT_SUPABASE_URL,
        supabase_anon_key=data.get("supabase_anon_key") or DEFAULT_SUPABASE_ANON_KEY,
        aquacontrol_email=email,
        aquacontrol_password=password,
        eheim_hub_host=data.get("eheim_hub_host") or DEFAULT_EHEIM_HUB_HOST,
        poll_interval_seconds=float(data.get("status_poll_seconds", 20)),
        command_interval_seconds=float(data.get("command_poll_seconds", 5)),
        autostart_enabled=bool(data.get("autostart_enabled", False)),
        start_minimized=bool(data.get("start_minimized", False)),
    )


def is_config_complete(config: BridgeConfig) -> bool:
    return bool(config.aquacontrol_email.strip() and config.aquacontrol_password.strip())


def save_config(config: BridgeConfig) -> None:
    _set_stored_password(config.aquacontrol_email, config.aquacontrol_password)
    write_json_config(asdict(config))


def erase_local_data() -> None:
    """Remove everything the bridge stored on this computer (right to erasure).

    Deletes the saved password from the OS credential store and removes the
    settings file. Does not touch the AquaControl account or any data in
    Supabase - use the AquaControl web app to delete your account/data there.
    """
    existing = read_json_config()
    email = (existing or {}).get("aquacontrol_email", "")
    _delete_stored_password(email)
    path = config_file_path()
    if path.exists():
        path.unlink()


# -- Environment-variable path (technical/self-hosted users) ----------------


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        print(
            f"Ontbrekende omgevingsvariabele: {name}. "
            "Kopieer .env.example naar .env en vul de waarden in.",
            file=sys.stderr,
        )
        sys.exit(1)
    return value


def load_config_from_env() -> BridgeConfig:
    """Load configuration the technical way: environment variables / .env."""
    return BridgeConfig(
        supabase_url=os.environ.get("SUPABASE_URL", "").strip() or DEFAULT_SUPABASE_URL,
        supabase_anon_key=os.environ.get("SUPABASE_ANON_KEY", "").strip() or DEFAULT_SUPABASE_ANON_KEY,
        aquacontrol_email=_require_env("AQUACONTROL_EMAIL"),
        aquacontrol_password=_require_env("AQUACONTROL_PASSWORD"),
        eheim_hub_host=os.environ.get("EHEIM_HUB_HOST", "").strip() or DEFAULT_EHEIM_HUB_HOST,
        poll_interval_seconds=float(os.environ.get("STATUS_POLL_SECONDS", "20")),
        command_interval_seconds=float(os.environ.get("COMMAND_POLL_SECONDS", "5")),
    )


def load_config() -> BridgeConfig:
    """Load configuration, preferring the GUI's saved settings file over env vars."""
    data = read_json_config()
    if data is not None:
        config = config_from_json(data)
        if is_config_complete(config):
            return config
    return load_config_from_env()
