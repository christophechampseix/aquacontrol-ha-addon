"""Windows-only helper to (un)register the bridge GUI to start when the user logs in.

Uses the per-user Registry Run key (HKCU), which needs no admin rights and
is the standard, well-documented way normal Windows applications add
themselves to startup.
"""

from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AquaControlBridge"


def _launch_command() -> str:
    """Command line used to (re)start the bridge GUI at login."""
    if getattr(sys, "frozen", False):
        # Running as a PyInstaller-built .exe.
        return f'"{sys.executable}"'
    # Running from source with a normal Python install: relaunch the same
    # interpreter with pythonw (no console window) running the gui module.
    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pythonw}" -m aquacontrol_bridge.gui'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False


def set_enabled(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
