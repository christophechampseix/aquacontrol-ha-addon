"""Helpers to describe EHEIM Digital devices and safely dispatch commands to them."""

from __future__ import annotations

import datetime
import enum
import inspect
import json
import logging
from typing import TYPE_CHECKING, Any

from eheimdigital.types import EheimDeviceType

if TYPE_CHECKING:
    from eheimdigital.device import EheimDigitalDevice

# Methods inherited from the base EheimDigitalDevice / internal plumbing that
# should never be exposed as a remotely callable command.
_BLOCKED_METHODS = {"update", "parse_message", "set_usrdta", "as_dict"}

_LOGGER = logging.getLogger("aquacontrol_bridge")

# Maps the library's device type enum to the slug used in AquaControl's
# `dash_eheim_devices.device_type` column.
_DEVICE_TYPE_SLUGS: dict[EheimDeviceType, str] = {
    EheimDeviceType.VERSION_EHEIM_EXT_FILTER: "professionel5e",
    EheimDeviceType.VERSION_EHEIM_EXT_HEATER: "thermocontrol",
    EheimDeviceType.VERSION_EHEIM_FEEDER: "autofeeder",
    EheimDeviceType.VERSION_EHEIM_CLASSIC_VARIO: "classicvario",
    EheimDeviceType.VERSION_EHEIM_PH_CONTROL: "phcontrol",
    EheimDeviceType.VERSION_EHEIM_CLASSIC_LED_CTRL_PLUS_E: "classicledcontrol",
    EheimDeviceType.VERSION_EHEIM_REEFLEX: "reeflexuv",
}


def device_type_slug(device_type: EheimDeviceType) -> str:
    """Return the AquaControl device_type slug for a given EHEIM device type."""
    return _DEVICE_TYPE_SLUGS.get(device_type, "other")


def _json_safe(value: Any) -> Any:
    """Recursively convert a value (which may contain IntEnum/StrEnum members) to
    something json.dumps can serialize without surprises."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "value") and not isinstance(value, (str, bytes)):
        # Enum members (IntEnum/StrEnum) -> their plain value.
        return value.value
    return value


def _annotation_kind(annotation: Any) -> str:
    """Classify a parameter's type hint into a coarse kind the frontend can render
    a sensible input for, without needing to understand Python typing."""
    if annotation is inspect.Parameter.empty:
        return "any"
    if isinstance(annotation, type) and issubclass(annotation, bool):
        return "boolean"
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        return "enum"
    if annotation is datetime.time:
        return "time"
    if annotation in (int, float):
        return "number"
    if annotation is dict or getattr(annotation, "__origin__", None) is dict:
        return "object"
    if annotation is str:
        return "string"
    return "any"


def _enum_choices(annotation: Any) -> list[dict[str, Any]] | None:
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        return [{"name": member.name, "value": member.value} for member in annotation]
    return None


def describe_available_commands(device: EheimDigitalDevice) -> list[dict[str, Any]]:
    """Introspect the public async setter methods available on a device instance.

    This is what powers the generic "advanced control" panel in AquaControl for
    device types that don't (yet) have a hand-built UI: every public, non-internal
    async method becomes something the app can offer as a command, without the
    bridge needing a hardcoded list per device family.

    Deliberately does NOT use inspect.getmembers(): that helper calls getattr()
    on every attribute name to apply the predicate, and some EHEIM device
    properties (e.g. EheimDigitalPHControl.acclimatization) raise a custom
    EheimDigitalDataMissingError - not AttributeError - when the device hasn't
    sent its data packet yet. inspect.getmembers only tolerates AttributeError
    internally, so any other exception from a property blows up the whole call
    (and, transitively, status sync for every device on the hub). Walking
    dir() ourselves and swallowing any getattr() error lets us simply skip
    attributes that aren't ready yet instead of crashing.
    """
    commands: list[dict[str, Any]] = []
    for name in dir(device):
        if name.startswith("_") or name in _BLOCKED_METHODS:
            continue
        try:
            member = getattr(device, name)
        except Exception:  # noqa: BLE001 - property not ready yet, or any other quirk
            continue
        if not inspect.iscoroutinefunction(member):
            continue
        sig = inspect.signature(member)
        params = []
        for p in sig.parameters.values():
            if p.name == "self":
                continue
            param: dict[str, Any] = {
                "name": p.name,
                "required": p.default is inspect.Parameter.empty,
                "kind": _annotation_kind(p.annotation),
            }
            choices = _enum_choices(p.annotation)
            if choices is not None:
                param["choices"] = choices
            params.append(param)
        commands.append({"method": name, "params": params})
    return commands


def device_status_payload(device: EheimDigitalDevice) -> dict[str, Any]:
    """Build the JSON status blob stored in dash_eheim_devices.status."""
    raw = device.as_dict()
    payload: dict[str, Any] = {
        "usrdta": _json_safe(raw.get("usrdta")),
        "online": True,
    }
    for key, value in raw.items():
        if key == "usrdta":
            continue
        payload[key] = _json_safe(value)
    try:
        payload["available_commands"] = describe_available_commands(device)
    except Exception:  # noqa: BLE001 - never let the advanced-command list break basic status sync
        _LOGGER.warning("Kon beschikbare commando's voor %s niet bepalen", getattr(device, "mac_address", "?"))
        payload["available_commands"] = []
    return payload


def safe_json_dumps(value: Any) -> str:
    return json.dumps(_json_safe(value))


class CommandError(Exception):
    """Raised when a queued command cannot be executed against a device."""


def _coerce_arg(value: Any, annotation: Any) -> Any:
    """Best-effort coercion of a JSON-decoded command argument (str/int/float/bool/
    dict/list/None) into the Python type a device method actually expects.

    Commands arrive from AquaControl as plain JSON, but some setters (filter
    mode, scheduled times, ...) take IntEnum members or datetime.time objects.
    Without this, calling those methods generically would silently do nothing
    or raise a confusing TypeError.
    """
    if annotation is inspect.Parameter.empty or value is None:
        return value
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        if isinstance(value, str) and value in annotation.__members__:
            return annotation[value]
        return annotation(value)
    if annotation is datetime.time:
        if isinstance(value, str) and ":" in value:
            hour, _, minute = value.partition(":")
            return datetime.time(int(hour), int(minute))
        if isinstance(value, (int, float)):
            minutes = int(value)
            return datetime.time(minutes // 60, minutes % 60)
    return value


async def execute_command(device: EheimDigitalDevice, method: str, args: dict[str, Any]) -> None:
    """Execute a single queued command against a connected device.

    Raises CommandError with a human-readable message on any problem, so the
    bridge can write it back to dash_device_commands.error for visibility in
    the AquaControl UI.
    """
    if method.startswith("_") or method in _BLOCKED_METHODS:
        raise CommandError(f"Methode '{method}' is niet toegestaan.")
    target = getattr(device, method, None)
    if target is None or not inspect.iscoroutinefunction(target):
        raise CommandError(f"Onbekende of ongeldige methode '{method}' voor dit toestel.")

    sig = inspect.signature(target)
    coerced: dict[str, Any] = {}
    for key, value in (args or {}).items():
        param = sig.parameters.get(key)
        coerced[key] = _coerce_arg(value, param.annotation) if param is not None else value

    try:
        await target(**coerced)
    except TypeError as err:
        raise CommandError(f"Verkeerde parameters voor '{method}': {err}") from err
    except Exception as err:  # noqa: BLE001 - surfaced to the user via the command row
        raise CommandError(str(err)) from err
