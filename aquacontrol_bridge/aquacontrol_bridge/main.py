"""Entry point for the AquaControl <-> EHEIM Digital local bridge.

Run this once on an always-on machine on the same local network / WiFi as your
EHEIM Digital hub (Raspberry Pi, NAS, home server, ...). It:

1. Connects to the EHEIM Digital hub over your local network (mDNS/WebSocket,
   exactly like the official EHEIM app does) and discovers every device
   attached to it (filters, heaters, feeders, LED controllers, ...).
2. Signs in to your AquaControl account and keeps the device list + live
   status of each device in sync with the cloud app.
3. Watches for commands you issue from the AquaControl web app (start feeding,
   change filter mode, ...) and executes them against the real hub.

See README.md in this folder for installation instructions.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import UTC, datetime
from typing import Any

from aiohttp import ClientSession
from eheimdigital.hub import EheimDigitalHub
from eheimdigital.types import EheimDeviceType
from supabase import Client, create_client

from .config import BridgeConfig, load_config
from .device_utils import CommandError, device_status_payload, device_type_slug, execute_command

_LOGGER = logging.getLogger("aquacontrol_bridge")


class Bridge:
    def __init__(self, config: BridgeConfig) -> None:
        self.config = config
        self.supabase: Client = create_client(config.supabase_url, config.supabase_anon_key)
        self.user_id: str | None = None
        self.hub_row_id: str | None = None
        self.session: ClientSession | None = None
        self.hub: EheimDigitalHub | None = None
        self._device_ids: dict[str, str] = {}  # mac_address -> dash_eheim_devices.id
        self._stopping = asyncio.Event()

    # -- Setup ---------------------------------------------------------

    def sign_in(self) -> None:
        _LOGGER.info("Aanmelden bij AquaControl als %s...", self.config.aquacontrol_email)
        result = self.supabase.auth.sign_in_with_password({
            "email": self.config.aquacontrol_email,
            "password": self.config.aquacontrol_password,
        })
        if result.user is None:
            raise RuntimeError("Aanmelden bij AquaControl is mislukt. Controleer e-mail/wachtwoord.")
        self.user_id = result.user.id
        _LOGGER.info("Aangemeld (user_id=%s).", self.user_id)

    async def device_found(self, mac_address: str, device_type: EheimDeviceType) -> None:
        _LOGGER.info(
            "Toestel gevonden: %s (%s)", mac_address, device_type.model_name or device_type_slug(device_type)
        )

    async def connect_hub(self) -> None:
        self.session = ClientSession()
        main_device_added_event = asyncio.Event()
        self.hub = EheimDigitalHub(
            host=self.config.eheim_hub_host,
            session=self.session,
            device_found_callback=self.device_found,
            main_device_added_event=main_device_added_event,
        )
        _LOGGER.info("Verbinden met EHEIM-hub op %s...", self.config.eheim_hub_host)
        await self.hub.connect()
        await self.hub.update()
        try:
            await asyncio.wait_for(main_device_added_event.wait(), timeout=15)
        except TimeoutError:
            _LOGGER.warning(
                "Nog geen hoofdtoestel gevonden na 15s. Blijf proberen op de achtergrond..."
            )

    # -- Supabase sync ---------------------------------------------------

    def _upsert_hub_row(self) -> None:
        if self.hub is None or self.hub.main is None:
            return
        mac_address = self.hub.main.mac_address
        payload = {
            "user_id": self.user_id,
            "mac_address": mac_address,
            "name": self.hub.main.name,
            "host": self.config.eheim_hub_host,
            "firmware_version": self.hub.main.sw_version_pretty,
            "last_seen_at": datetime.now(UTC).isoformat(),
        }
        response = (
            self.supabase.table("dash_eheim_hubs")
            .upsert(payload, on_conflict="user_id,mac_address")
            .execute()
        )
        if response.data:
            self.hub_row_id = response.data[0]["id"]

    def _upsert_device_row(self, mac_address: str, device: Any) -> None:
        if self.hub_row_id is None:
            return
        slug = device_type_slug(device.device_type)
        status = device_status_payload(device)
        existing = (
            self.supabase.table("dash_eheim_devices")
            .select("id")
            .eq("hub_id", self.hub_row_id)
            .eq("mac_address", mac_address)
            .maybe_single()
            .execute()
        )
        # .maybe_single().execute() returns None (not a response object with
        # data=None) when zero rows match, on some supabase-py/postgrest-py
        # versions - handle both shapes rather than assuming existing.data
        # is always safe to read.
        existing_data = getattr(existing, "data", None)
        common = {
            "name": device.name,
            "model": device.device_type.model_name or slug,
            "device_type": slug,
            "status": status,
            "status_updated_at": datetime.now(UTC).isoformat(),
        }
        if existing_data:
            self._device_ids[mac_address] = existing_data["id"]
            self.supabase.table("dash_eheim_devices").update(common).eq(
                "id", existing_data["id"]
            ).execute()
        else:
            insert_payload = {
                **common,
                "user_id": self.user_id,
                "hub_id": self.hub_row_id,
                "mac_address": mac_address,
                "connection": "network",
            }
            created = self.supabase.table("dash_eheim_devices").insert(insert_payload).execute()
            if created.data:
                self._device_ids[mac_address] = created.data[0]["id"]

    def sync_status(self) -> None:
        if self.hub is None:
            return
        try:
            self._upsert_hub_row()
        except Exception:
            _LOGGER.exception("Synchroniseren van hub-status naar AquaControl is mislukt")
            return
        # Each device is synced independently: one device that isn't fully
        # ready yet (e.g. hasn't sent its first data packet) must not stop
        # the others from syncing.
        for mac_address, device in self.hub.devices.items():
            try:
                self._upsert_device_row(mac_address, device)
            except Exception:
                _LOGGER.exception(
                    "Synchroniseren van toestel %s naar AquaControl is mislukt", mac_address
                )

    # -- Command handling -------------------------------------------------

    def _fetch_pending_commands(self) -> list[dict[str, Any]]:
        if not self._device_ids:
            return []
        device_ids = list(self._device_ids.values())
        response = (
            self.supabase.table("dash_device_commands")
            .select("id, device_id, command")
            .eq("status", "pending")
            .in_("device_id", device_ids)
            .execute()
        )
        return response.data or []

    async def process_commands(self) -> None:
        if self.hub is None:
            return
        try:
            pending = self._fetch_pending_commands()
        except Exception:
            _LOGGER.exception("Ophalen van commando's is mislukt")
            return

        mac_by_device_id = {v: k for k, v in self._device_ids.items()}
        for row in pending:
            device_id = row["device_id"]
            mac_address = mac_by_device_id.get(device_id)
            device = self.hub.devices.get(mac_address) if mac_address else None
            command = row.get("command") or {}
            method = command.get("method", "")
            args = command.get("args", {}) or {}
            try:
                if device is None:
                    raise CommandError("Toestel is momenteel niet verbonden met de hub.")
                await execute_command(device, method, args)
                self.supabase.table("dash_device_commands").update({
                    "status": "done",
                    "executed_at": datetime.now(UTC).isoformat(),
                    "error": None,
                }).eq("id", row["id"]).execute()
                _LOGGER.info("Commando '%s' uitgevoerd op %s", method, mac_address)
            except CommandError as err:
                self.supabase.table("dash_device_commands").update({
                    "status": "error",
                    "executed_at": datetime.now(UTC).isoformat(),
                    "error": str(err),
                }).eq("id", row["id"]).execute()
                _LOGGER.warning("Commando '%s' op %s mislukt: %s", method, mac_address, err)

    # -- Main loops --------------------------------------------------------

    async def status_loop(self) -> None:
        while not self._stopping.is_set():
            if self.hub is not None:
                try:
                    await self.hub.update()
                except Exception:
                    _LOGGER.exception("Vernieuwen van toestelstatus via de hub is mislukt")
                # Give devices a moment to answer over the websocket before reading state.
                await asyncio.sleep(2)
                self.sync_status()
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=self.config.poll_interval_seconds)
            except TimeoutError:
                pass

    async def command_loop(self) -> None:
        while not self._stopping.is_set():
            await self.process_commands()
            try:
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self.config.command_interval_seconds
                )
            except TimeoutError:
                pass

    async def run(self) -> None:
        self.sign_in()
        await self.connect_hub()
        self.sync_status()
        _LOGGER.info(
            "Bridge actief: %d toestel(len) gevonden. Wachten op statuswijzigingen en commando's...",
            len(self.hub.devices) if self.hub else 0,
        )
        await asyncio.gather(self.status_loop(), self.command_loop())

    async def stop(self) -> None:
        self._stopping.set()
        if self.hub is not None:
            await self.hub.close()
        if self.session is not None:
            await self.session.close()


async def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    config = load_config()
    bridge = Bridge(config)

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _handle_signal() -> None:
        _LOGGER.info("Afsluiten...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:
            # Not available on some platforms (e.g. Windows) - Ctrl+C still raises KeyboardInterrupt.
            pass

    run_task = asyncio.ensure_future(bridge.run())
    stop_task = asyncio.ensure_future(stop_event.wait())
    done, pending = await asyncio.wait({run_task, stop_task}, return_when=asyncio.FIRST_COMPLETED)
    await bridge.stop()
    for task in pending:
        task.cancel()


def run() -> None:
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
