"""Simple point-and-click window for non-technical users (mainly Windows).

Run with:  python -m aquacontrol_bridge.gui

Shows a setup form the first time (AquaControl email/password + optional
EHEIM hub hostname), saves it, and then keeps a small status window open
while the bridge runs in the background - including a system tray icon so
it can keep syncing quietly in the background. No command line, no .env
file editing - see bridge/WINDOWS_INSTALLATIE.md for the full walkthrough.
"""

from __future__ import annotations

import asyncio
import logging
import logging.handlers
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from . import updates, windows_autostart
from .config import (
    BridgeConfig,
    DEFAULT_EHEIM_HUB_HOST,
    DEFAULT_SUPABASE_ANON_KEY,
    DEFAULT_SUPABASE_URL,
    config_dir,
    config_from_json,
    erase_local_data,
    is_config_complete,
    read_json_config,
    save_config,
)
from .main import Bridge
from .privacy import PRIVACY_SUMMARY_NL, PRIVACY_TEXT_NL

try:
    from . import __version__ as APP_VERSION
except ImportError:  # pragma: no cover - defensive only
    APP_VERSION = "1.3.0"

# System tray support is optional at import time: pystray's Windows backend
# is what actually ships to users (see WINDOWS_INSTALLATIE.md), but if it's
# ever missing for some reason the app should still run as a normal window
# instead of failing to start.
try:
    import pystray
    from PIL import Image, ImageTk

    _TRAY_AVAILABLE = True
except ImportError:  # pragma: no cover - defensive only
    _TRAY_AVAILABLE = False

WINDOW_TITLE = "AquaControl Bridge"
ASSETS_DIR = Path(__file__).parent / "assets"
LOG_FILE = config_dir() / "bridge.log"

_LOGGER = logging.getLogger("aquacontrol_bridge")

# -- Brand palette (matches the AquaControl web app's tailwind.config.js) ---
BRAND_PRIMARY = "#0891b2"       # brand-600
BRAND_PRIMARY_DARK = "#0e7490"  # brand-700
BRAND_PRIMARY_DARKER = "#155e75"
BRAND_BG = "#f1f5f9"
BRAND_SURFACE = "#ffffff"
BRAND_TEXT = "#0f172a"
BRAND_MUTED = "#64748b"
BRAND_BORDER = "#dde3ea"
BRAND_DANGER = "#dc2626"
BRAND_DANGER_DARK = "#b91c1c"
CONSOLE_BG = "#0f172a"
CONSOLE_FG = "#cbd5e1"


def _apply_window_icon(window: tk.Misc) -> None:
    """Best-effort app icon. Never fatal if the icon can't be loaded."""
    ico_path = ASSETS_DIR / "icon.ico"
    try:
        if ico_path.exists():
            window.iconbitmap(default=str(ico_path))
    except tk.TclError:
        pass  # e.g. running on a platform/theme that rejects .ico icons


def _configure_style(root: tk.Tk) -> ttk.Style:
    """Applies the AquaControl brand palette on top of ttk's 'clam' theme.

    Tkinter's default Windows themes ('vista'/'winnative') mostly ignore
    custom colour configuration, which is why the previous version of this
    GUI looked like an unstyled 1990s dialog. 'clam' is the standard
    cross-platform theme that actually respects ttk.Style().configure(...).
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass  # fall back to whatever the platform default is

    root.configure(background=BRAND_BG)

    style.configure("TFrame", background=BRAND_BG)
    style.configure("Surface.TFrame", background=BRAND_SURFACE)
    style.configure("TLabel", background=BRAND_BG, foreground=BRAND_TEXT, font=("Segoe UI", 10))
    style.configure("Header.TLabel", background=BRAND_BG, foreground=BRAND_TEXT, font=("Segoe UI", 14, "bold"))
    style.configure("Muted.TLabel", background=BRAND_BG, foreground=BRAND_MUTED, font=("Segoe UI", 9))
    style.configure(
        "Badge.TLabel",
        background=BRAND_PRIMARY,
        foreground="white",
        font=("Segoe UI", 8, "bold"),
        padding=(6, 2),
    )
    style.configure(
        "StatusOk.TLabel", background=BRAND_BG, foreground="#15803d", font=("Segoe UI", 10, "bold")
    )

    style.configure(
        "TButton",
        background=BRAND_PRIMARY,
        foreground="white",
        font=("Segoe UI", 10),
        padding=(14, 7),
        borderwidth=0,
        focuscolor=BRAND_BG,
    )
    style.map(
        "TButton",
        background=[("active", BRAND_PRIMARY_DARK), ("pressed", BRAND_PRIMARY_DARKER)],
        foreground=[("disabled", "#e2e8f0")],
    )
    style.configure(
        "Secondary.TButton",
        background="#e2e8f0",
        foreground=BRAND_TEXT,
        font=("Segoe UI", 10),
        padding=(12, 6),
        borderwidth=0,
    )
    style.map("Secondary.TButton", background=[("active", "#cbd5e1"), ("pressed", "#b6c2d1")])
    style.configure(
        "Danger.TButton",
        background=BRAND_DANGER,
        foreground="white",
        font=("Segoe UI", 10),
        padding=(12, 6),
        borderwidth=0,
    )
    style.map("Danger.TButton", background=[("active", BRAND_DANGER_DARK), ("pressed", "#991b1b")])
    style.configure(
        "Link.TButton",
        background=BRAND_BG,
        foreground=BRAND_PRIMARY_DARK,
        font=("Segoe UI", 9, "underline"),
        padding=(0, 0),
        borderwidth=0,
    )
    style.map("Link.TButton", foreground=[("active", BRAND_PRIMARY_DARKER)])

    style.configure("TCheckbutton", background=BRAND_BG, foreground=BRAND_TEXT, font=("Segoe UI", 10))
    style.map("TCheckbutton", background=[("active", BRAND_BG)])
    style.configure("TEntry", fieldbackground="white", bordercolor=BRAND_BORDER, lightcolor=BRAND_BORDER, padding=4)
    style.configure("TLabelframe", background=BRAND_BG, bordercolor=BRAND_BORDER)
    style.configure("TLabelframe.Label", background=BRAND_BG, foreground=BRAND_PRIMARY_DARK, font=("Segoe UI", 10, "bold"))
    style.configure(
        "UpdateBanner.TFrame", background="#e0f2fe", relief="flat"
    )
    style.configure("UpdateBanner.TLabel", background="#e0f2fe", foreground=BRAND_PRIMARY_DARKER, font=("Segoe UI", 9, "bold"))

    return style


def _load_header_logo(size: int = 30):
    """Best-effort small logo for the header. Returns None if unavailable."""
    if not _TRAY_AVAILABLE:  # Pillow ships alongside pystray - see import above
        return None
    png_path = ASSETS_DIR / "icon.png"
    try:
        image = Image.open(png_path).resize((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(image)
    except Exception:  # noqa: BLE001 - purely cosmetic, never fatal
        return None


class QueueLogHandler(logging.Handler):
    """Forwards log records from the background asyncio thread to the GUI thread."""

    def __init__(self, log_queue: "queue.Queue[str]") -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        self.log_queue.put(self.format(record))


def _setup_file_logging() -> None:
    """Rotating log file for troubleshooting - never contains credentials.

    The bridge's own logging calls (see main.py) only ever log the email
    address for context, never the password, so this file is safe to send
    to support if something isn't working.
    """
    root_logger = logging.getLogger("aquacontrol_bridge")
    if any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root_logger.handlers):
        return  # already configured (e.g. GUI re-created within the same process)
    handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)


class PrivacyDialog(tk.Toplevel):
    """Read-only popup showing the full Dutch privacy text (see privacy.py)."""

    def __init__(self, parent: tk.Tk) -> None:
        super().__init__(parent)
        self.title("Privacyverklaring")
        self.geometry("520x480")
        self.configure(background=BRAND_BG)
        _apply_window_icon(self)

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)

        text_frame = ttk.Frame(frame)
        text_frame.pack(fill="both", expand=True)
        text_widget = tk.Text(
            text_frame,
            wrap="word",
            font=("Segoe UI", 9),
            padx=8,
            pady=8,
            relief="flat",
            borderwidth=1,
            highlightbackground=BRAND_BORDER,
            highlightthickness=1,
        )
        text_widget.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(text_frame, command=text_widget.yview)
        scrollbar.pack(side="right", fill="y")
        text_widget.configure(yscrollcommand=scrollbar.set)
        text_widget.insert("1.0", PRIVACY_TEXT_NL)
        text_widget.configure(state="disabled")

        ttk.Button(frame, text="Sluiten", style="Secondary.TButton", command=self.destroy).pack(anchor="e", pady=(8, 0))
        self.transient(parent)
        self.grab_set()


def _build_scrollable_container(root: tk.Tk) -> ttk.Frame:
    """A padded content frame that scrolls if it grows taller than the window.

    Belt-and-braces fix for cut-off content: the window itself is resizable
    with a sane default size, and on top of that this makes sure a user with
    larger Windows text/DPI scaling (or a future screen with more content)
    always has a working scrollbar rather than buttons hidden below the
    visible area.
    """
    outer = ttk.Frame(root)
    outer.pack(fill="both", expand=True)

    canvas = tk.Canvas(outer, highlightthickness=0, background=BRAND_BG)
    scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    content = ttk.Frame(canvas, padding=18)
    content_window = canvas.create_window((0, 0), window=content, anchor="nw")

    def _on_content_configure(_event: tk.Event) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_configure(event: tk.Event) -> None:
        # Keep the inner frame exactly as wide as the visible canvas so text
        # wraps correctly instead of being clipped horizontally.
        canvas.itemconfig(content_window, width=event.width)

    content.bind("<Configure>", _on_content_configure)
    canvas.bind("<Configure>", _on_canvas_configure)

    def _on_mousewheel(event: tk.Event) -> None:
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # Only capture the mouse wheel while the cursor is actually over this
    # canvas (not globally) - otherwise scrolling inside a separate window,
    # like the privacy text popup, would fight with this one.
    canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", _on_mousewheel))
    canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

    return content


class App:
    def __init__(self) -> None:
        _setup_file_logging()

        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        # Give the window a sensible starting size, but never trap content:
        # it's resizable, has a minimum size, and the content area below
        # scrolls if it doesn't fit (important on systems with larger
        # Windows text/DPI scaling, where a fixed-size window can otherwise
        # cut off buttons at the bottom - see WINDOWS_INSTALLATIE.md).
        self.root.geometry("560x620")
        self.root.minsize(440, 340)
        self.root.resizable(True, True)
        _apply_window_icon(self.root)
        _configure_style(self.root)
        self._header_logo = _load_header_logo()  # keep a reference - Tk drops GC'd images

        self.log_queue: "queue.Queue[str]" = queue.Queue()
        self.bridge_thread: threading.Thread | None = None
        self.bridge_loop: asyncio.AbstractEventLoop | None = None
        self.bridge: Bridge | None = None

        self.tray_icon: "pystray.Icon | None" = None
        self._tray_notice_shown = False
        self.update_info: updates.UpdateInfo | None = None
        self.update_banner_frame: ttk.Frame | None = None
        self.current_config: BridgeConfig | None = None

        self.container = _build_scrollable_container(self.root)

        existing = read_json_config()
        config = config_from_json(existing) if existing else None
        if config and is_config_complete(config):
            self.show_status(config)
            if config.start_minimized:
                # Start hidden in the system tray rather than as a visible
                # window - the tray icon is what the user asked for ("naast
                # de klok"), so a fresh launch (e.g. via autostart at login)
                # should go straight there instead of flashing a window.
                self.root.after(300, self._hide_to_tray)
        else:
            self.show_setup(config)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def run(self) -> None:
        self.root.mainloop()

    # -- Header helper ------------------------------------------------------

    def _build_header(self, parent: ttk.Frame, subtitle: str | None = None) -> None:
        header = ttk.Frame(parent)
        header.pack(fill="x", pady=(0, 4))
        if self._header_logo is not None:
            ttk.Label(header, image=self._header_logo, background=BRAND_BG).pack(side="left", padx=(0, 8))
        title_box = ttk.Frame(header)
        title_box.pack(side="left")
        title_row = ttk.Frame(title_box)
        title_row.pack(anchor="w")
        ttk.Label(title_row, text=WINDOW_TITLE, style="Header.TLabel").pack(side="left")
        ttk.Label(title_row, text=f"v{APP_VERSION}", style="Badge.TLabel").pack(side="left", padx=(8, 0))
        if subtitle:
            ttk.Label(title_box, text=subtitle, style="Muted.TLabel").pack(anchor="w")

    # -- Setup screen -----------------------------------------------------

    def show_setup(self, existing: BridgeConfig | None) -> None:
        for child in self.container.winfo_children():
            child.destroy()

        self._build_header(self.container, subtitle="Verbind AquaControl met je EHEIM-toestellen")
        ttk.Label(
            self.container,
            text="Vul hieronder je gewone AquaControl-inloggegevens in.",
            wraplength=480,
            justify="left",
        ).pack(anchor="w", pady=(6, 12))

        form = ttk.Frame(self.container)
        form.pack(fill="x")

        ttk.Label(form, text="E-mailadres").grid(row=0, column=0, sticky="w", pady=5)
        email_var = tk.StringVar(value=existing.aquacontrol_email if existing else "")
        ttk.Entry(form, textvariable=email_var, width=36).grid(row=0, column=1, pady=5)

        ttk.Label(form, text="Wachtwoord").grid(row=1, column=0, sticky="w", pady=5)
        password_var = tk.StringVar(value=existing.aquacontrol_password if existing else "")
        ttk.Entry(form, textvariable=password_var, show="•", width=36).grid(row=1, column=1, pady=5)

        ttk.Label(form, text="EHEIM-hub (geavanceerd)").grid(row=2, column=0, sticky="w", pady=5)
        host_var = tk.StringVar(value=existing.eheim_hub_host if existing else DEFAULT_EHEIM_HUB_HOST)
        ttk.Entry(form, textvariable=host_var, width=36).grid(row=2, column=1, pady=5)
        ttk.Label(
            self.container,
            text="Laat dit op 'eheimdigital.local' staan, tenzij je zelf weet dat je hub een ander adres nodig heeft.",
            wraplength=480,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        autostart_var = tk.BooleanVar(value=existing.autostart_enabled if existing else True)
        ttk.Checkbutton(
            self.container,
            text="Automatisch starten wanneer ik inlog op deze computer",
            variable=autostart_var,
        ).pack(anchor="w", pady=(4, 2))

        start_minimized_var = tk.BooleanVar(value=existing.start_minimized if existing else True)
        tray_hint = " (icoontje naast de klok)" if _TRAY_AVAILABLE else ""
        ttk.Checkbutton(
            self.container,
            text=f"Gestart verbergen in het systeemvak{tray_hint}",
            variable=start_minimized_var,
        ).pack(anchor="w", pady=(0, 10))

        # -- Privacy notice: shown up front, before any credential is saved.
        privacy_frame = ttk.LabelFrame(self.container, text="Jouw gegevens")
        privacy_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(
            privacy_frame,
            text=PRIVACY_SUMMARY_NL,
            wraplength=460,
            justify="left",
        ).pack(anchor="w", padx=8, pady=(6, 2))
        ttk.Button(
            privacy_frame,
            text="Volledige privacyverklaring lezen",
            style="Link.TButton",
            command=lambda: PrivacyDialog(self.root),
        ).pack(anchor="w", padx=8, pady=(0, 8))

        error_var = tk.StringVar(value="")
        error_label = ttk.Label(self.container, textvariable=error_var, foreground=BRAND_DANGER, wraplength=460)
        error_label.pack(anchor="w")

        def on_save() -> None:
            email = email_var.get().strip()
            password = password_var.get()
            if not email or not password:
                error_var.set("Vul zowel je e-mailadres als wachtwoord in.")
                return
            config = BridgeConfig(
                supabase_url=(existing.supabase_url if existing else "") or DEFAULT_SUPABASE_URL,
                supabase_anon_key=(existing.supabase_anon_key if existing else "") or DEFAULT_SUPABASE_ANON_KEY,
                aquacontrol_email=email,
                aquacontrol_password=password,
                eheim_hub_host=host_var.get().strip() or DEFAULT_EHEIM_HUB_HOST,
                poll_interval_seconds=existing.poll_interval_seconds if existing else 20,
                command_interval_seconds=existing.command_interval_seconds if existing else 5,
                autostart_enabled=autostart_var.get(),
                start_minimized=start_minimized_var.get(),
            )
            save_config(config)
            windows_autostart.set_enabled(config.autostart_enabled)
            self.show_status(config)

        ttk.Button(self.container, text="Opslaan en starten", command=on_save).pack(anchor="e", pady=(6, 0))

    # -- Status screen ------------------------------------------------------

    def show_status(self, config: BridgeConfig) -> None:
        self.current_config = config
        for child in self.container.winfo_children():
            child.destroy()

        self._build_header(self.container)

        self.update_banner_frame = None
        if self.update_info is not None:
            self._render_update_banner()

        self.status_var = tk.StringVar(value="Opstarten...")
        ttk.Label(self.container, textvariable=self.status_var, wraplength=480).pack(anchor="w", pady=(6, 8))

        log_frame = ttk.Frame(self.container, style="Surface.TFrame")
        log_frame.pack(fill="both", expand=True, pady=(0, 10))
        self.log_text = tk.Text(
            log_frame,
            height=12,
            width=60,
            state="disabled",
            font=("Consolas", 9),
            background=CONSOLE_BG,
            foreground=CONSOLE_FG,
            insertbackground=CONSOLE_FG,
            relief="flat",
            padx=10,
            pady=8,
            borderwidth=0,
        )
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scrollbar.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scrollbar.set)

        button_row = ttk.Frame(self.container)
        button_row.pack(fill="x")
        ttk.Button(
            button_row, text="Instellingen", style="Secondary.TButton", command=lambda: self.show_setup(config)
        ).pack(side="left")
        ttk.Button(
            button_row, text="Privacyverklaring", style="Secondary.TButton", command=lambda: PrivacyDialog(self.root)
        ).pack(side="left", padx=(6, 0))
        ttk.Button(
            button_row,
            text="Verwijder mijn gegevens op deze computer",
            style="Danger.TButton",
            command=self.on_erase_data,
        ).pack(side="right")

        if _TRAY_AVAILABLE:
            footer_text = (
                "Sluit dit venster gerust met het kruisje - de bridge blijft actief in het "
                "systeemvak naast de klok. Klik op het icoontje om het venster weer te openen."
            )
        else:
            footer_text = (
                "Je mag dit venster minimaliseren. Zolang het openstaat (ook geminimaliseerd), "
                "blijft de verbinding met je EHEIM-toestellen actief."
            )
        ttk.Label(
            self.container,
            text=footer_text,
            wraplength=480,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        self.start_bridge(config)
        self.start_tray_icon()
        self.check_for_updates_async()
        self.root.after(300, self.poll_log_queue)

    # -- Update check ---------------------------------------------------

    def check_for_updates_async(self) -> None:
        def worker() -> None:
            info = updates.check_for_update(APP_VERSION)
            if info is not None:
                self.root.after(0, lambda: self._on_update_found(info))

        threading.Thread(target=worker, daemon=True).start()
        # Check again periodically so a long-running install eventually
        # notices new releases too, without needing to be restarted.
        self.root.after(6 * 60 * 60 * 1000, self.check_for_updates_async)

    def _on_update_found(self, info: updates.UpdateInfo) -> None:
        self.update_info = info
        if hasattr(self, "container") and self.container.winfo_exists():
            self._render_update_banner()

    def _render_update_banner(self) -> None:
        if self.update_info is None:
            return
        if self.update_banner_frame is not None and self.update_banner_frame.winfo_exists():
            return  # already showing

        banner = ttk.Frame(self.container, style="UpdateBanner.TFrame", padding=10)
        banner.pack(fill="x", pady=(0, 10), before=self.container.winfo_children()[1] if len(self.container.winfo_children()) > 1 else None)
        ttk.Label(
            banner,
            text=f"Nieuwe versie beschikbaar: v{self.update_info.version}",
            style="UpdateBanner.TLabel",
        ).pack(side="left")
        ttk.Button(
            banner,
            text="Downloaden",
            command=lambda: webbrowser.open(self.update_info.download_url),
        ).pack(side="right")
        self.update_banner_frame = banner

    def start_bridge(self, config: BridgeConfig) -> None:
        if self.bridge_thread and self.bridge_thread.is_alive():
            return

        handler = QueueLogHandler(self.log_queue)
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
        root_logger = logging.getLogger("aquacontrol_bridge")
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)

        def worker() -> None:
            loop = asyncio.new_event_loop()
            self.bridge_loop = loop
            asyncio.set_event_loop(loop)
            self.bridge = Bridge(config)
            self.log_queue.put("STATUS::Verbinden met AquaControl...")
            try:
                loop.run_until_complete(self.bridge.run())
            except Exception as err:  # noqa: BLE001 - shown to the user, not a crash
                self.log_queue.put(f"STATUS::Fout: {err}")
            finally:
                loop.close()

        self.bridge_thread = threading.Thread(target=worker, daemon=True)
        self.bridge_thread.start()

    def poll_log_queue(self) -> None:
        try:
            while True:
                line = self.log_queue.get_nowait()
                if line.startswith("STATUS::"):
                    self.status_var.set(line.removeprefix("STATUS::"))
                else:
                    self.log_text.configure(state="normal")
                    self.log_text.insert("end", line + "\n")
                    self.log_text.see("end")
                    self.log_text.configure(state="disabled")
                    if "Bridge actief" in line:
                        self.status_var.set("Verbonden — de app synct nu automatisch.")
                    elif "Verbinden met EHEIM-hub" in line:
                        self.status_var.set("Verbinden met je EHEIM-hub...")
        except queue.Empty:
            pass
        self.root.after(300, self.poll_log_queue)

    # -- System tray ------------------------------------------------------

    def start_tray_icon(self) -> None:
        """Creates the tray icon (idempotent) so it's ready before the user
        ever closes the window - not just lazily on first close."""
        if not _TRAY_AVAILABLE or self.tray_icon is not None:
            return
        try:
            image = Image.open(ASSETS_DIR / "icon.png")
        except Exception:  # noqa: BLE001 - tray icon is a nice-to-have, never fatal
            _LOGGER.debug("Kon systeemvak-icoon niet laden", exc_info=True)
            return

        menu = pystray.Menu(
            pystray.MenuItem("Openen", self._tray_show, default=True),
            pystray.MenuItem("Instellingen", self._tray_open_settings),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Afsluiten", self._tray_quit),
        )
        try:
            self.tray_icon = pystray.Icon("aquacontrol_bridge", image, WINDOW_TITLE, menu)
            # pystray's own event loop blocks, so it needs its own thread;
            # its callbacks (below) run on that thread and must be marshaled
            # back to the Tk main thread via root.after(...) before touching
            # any widget.
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception:  # noqa: BLE001 - never let a tray failure take the app down
            _LOGGER.debug("Kon systeemvak-icoon niet starten", exc_info=True)
            self.tray_icon = None

    def _tray_show(self, icon=None, item=None) -> None:  # noqa: ANN001 - pystray callback signature
        self.root.after(0, self._show_window)

    def _tray_open_settings(self, icon=None, item=None) -> None:  # noqa: ANN001
        def _open() -> None:
            self._show_window()
            if self.current_config is not None:
                self.show_setup(self.current_config)

        self.root.after(0, _open)

    def _tray_quit(self, icon=None, item=None) -> None:  # noqa: ANN001
        self.root.after(0, self.quit_app)

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _hide_to_tray(self) -> None:
        self.start_tray_icon()
        self.root.withdraw()

    # -- Closing / quitting -------------------------------------------------

    def on_close(self) -> None:
        """The window's [X] button: hide to the tray instead of quitting,
        so the sync with EHEIM devices keeps running in the background -
        matching how most tray-integrated Windows apps behave."""
        if _TRAY_AVAILABLE:
            self._hide_to_tray()
            if self.tray_icon is not None and not self._tray_notice_shown:
                self._tray_notice_shown = True
                try:
                    self.tray_icon.notify(
                        "AquaControl Bridge blijft actief en verbonden. Klik op het icoontje "
                        "naast de klok om het venster weer te openen.",
                        WINDOW_TITLE,
                    )
                except Exception:  # noqa: BLE001 - the notification is cosmetic
                    pass
        else:
            self.quit_app()

    def quit_app(self) -> None:
        """Actually stops the bridge and exits - reachable via the tray
        menu's 'Afsluiten', or directly on close when the tray isn't
        available."""
        if self.bridge and self.bridge_loop:
            asyncio.run_coroutine_threadsafe(self.bridge.stop(), self.bridge_loop)
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:  # noqa: BLE001
                pass
        self.root.destroy()

    def on_erase_data(self) -> None:
        confirmed = messagebox.askyesno(
            "Gegevens verwijderen",
            "Dit verwijdert je opgeslagen e-mailadres en wachtwoord van deze computer "
            "(uit Windows Credential Manager en het instellingenbestand) en schakelt "
            "automatisch starten uit. Je AquaControl-account en de gegevens in de app "
            "zelf blijven bestaan.\n\nDoorgaan?",
            parent=self.root,
        )
        if not confirmed:
            return
        windows_autostart.set_enabled(False)
        erase_local_data()
        messagebox.showinfo(
            "Gegevens verwijderd",
            "Je gegevens zijn van deze computer verwijderd. De bridge stopt nu.",
            parent=self.root,
        )
        self.quit_app()


def main() -> None:
    app = App()
    try:
        app.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
