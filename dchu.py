"""
N-Glow7 - native bridge to Clevo's InsydeDCHU.dll (Acer Aspire 7 A715-79G / NP50RNA).

The Aspire 7 (India variant) exposes a single-zone RGB keyboard through Clevo's
DCHU driver.  Control Center talks to it via the exported symbol:

    int SetDCHU_Data(int command, unsigned char *data, int length)

with command 103 (0x67) and a 4 byte payload whose last byte selects the action:

    [ R, G, B, 0xF0 ]   set colour          (order is GRB by default on this EC)
    [ L, 0, 0, 0xF4 ]   set brightness      (0..255)
    [ 0, 0, 0, 0x30 ]   firmware breathing
    [ 0, 0, 0, 0x90 ]   firmware colour cycle
    [ 0, 0, 0, 0xA0 ]   firmware strobe
    [ 0, 0x10, 0, 0 ]   backlight on
    [ 0, 0xA0, 0, 0 ]   backlight off

No administrator rights are required: the DLL relays the packet to the EC
through AcpiBridge.sys, which the DCHU package installs.
"""

from __future__ import annotations

import ctypes
import os
import sys
import winreg

KEYBOARD_CMD = 103

PKT_ON = (0x00, 0x10, 0x00, 0x00)
PKT_OFF = (0x00, 0xA0, 0x00, 0x00)

MODE_NONE = 0x00
MODE_BREATH = 0x30
MODE_CYCLE = 0x90
MODE_STROBE = 0xA0

ORDERS = {
    "GRB": (1, 0, 2),
    "RGB": (0, 1, 2),
    "RBG": (0, 2, 1),
    "GBR": (1, 2, 0),
    "BRG": (2, 0, 1),
    "BGR": (2, 1, 0),
}

COMMON_PATHS = [
    r"C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll",
    r"C:\Program Files\ControlCenter\InsydeDCHU.dll",
    r"C:\Program Files (x86)\Insyde\InsydeDCHU.dll",
    r"C:\Program Files\Insyde\InsydeDCHU.dll",
    r"C:\Program Files (x86)\Control Center\InsydeDCHU.dll",
    r"C:\Program Files\Control Center\InsydeDCHU.dll",
    r"C:\Program Files (x86)\Clevo\ControlCenter\InsydeDCHU.dll",
]

EXPORTS = ("SetDCHU_Data", "SetDCHU_DataEx", "SetDCHUData")


class DchuError(RuntimeError):
    pass


class Dchu:
    """Thin, defensive wrapper around the vendor DLL."""

    def __init__(self) -> None:
        self._lib = None
        self._fn = None
        self._dir_handle = None
        self.path: str | None = None
        self.export: str | None = None
        self.last_result: int | None = None
        self.last_error: str | None = None
        self.order: str = "GRB"

    # ------------------------------------------------------------------ discovery
    @staticmethod
    def discover() -> list[str]:
        found: list[str] = []
        for p in COMMON_PATHS:
            if os.path.isfile(p) and p not in found:
                found.append(p)

        # Installed Control Center locations from the registry.
        roots = (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        )
        for hive, sub in roots:
            try:
                with winreg.OpenKey(hive, sub) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, name) as app:
                                try:
                                    label = str(winreg.QueryValueEx(app, "DisplayName")[0])
                                except OSError:
                                    continue
                                if not any(t in label.lower() for t in ("control", "clevo", "dchu", "lighting", "insyde")):
                                    continue
                                try:
                                    loc = str(winreg.QueryValueEx(app, "InstallLocation")[0])
                                except OSError:
                                    continue
                                if loc:
                                    cand = os.path.join(loc, "InsydeDCHU.dll")
                                    if os.path.isfile(cand) and cand not in found:
                                        found.append(cand)
                        except OSError:
                            continue
            except OSError:
                continue

        if not found:
            found = Dchu._scan_program_files()
        return found

    @staticmethod
    def _scan_program_files() -> list[str]:
        hits: list[str] = []
        roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), r"C:\Program Files (x86)", r"C:\Program Files"]
        seen: set[str] = set()
        for root in [r for r in roots if r and os.path.isdir(r)]:
            if root in seen:
                continue
            seen.add(root)
            try:
                for entry in os.scandir(root):
                    if not entry.is_dir():
                        continue
                    direct = os.path.join(entry.path, "InsydeDCHU.dll")
                    if os.path.isfile(direct):
                        hits.append(direct)
                        continue
                    try:
                        for sub in os.scandir(entry.path):
                            if sub.is_dir():
                                deep = os.path.join(sub.path, "InsydeDCHU.dll")
                                if os.path.isfile(deep):
                                    hits.append(deep)
                    except OSError:
                        continue
            except OSError:
                continue
        return hits

    # ---------------------------------------------------------------------- loading
    @property
    def available(self) -> bool:
        return self._fn is not None

    def load(self, path: str | None = None) -> bool:
        self.unload()
        candidates = [path] if path else self.discover()
        last: str | None = "InsydeDCHU.dll was not found in the usual Control Center folders."
        for cand in candidates:
            if not cand or not os.path.isfile(cand):
                last = f"InsydeDCHU.dll not found at {cand or 'any known location'}"
                continue
            try:
                if not sys.maxsize > 2**32:
                    raise DchuError("N-Glow7 must run as a 64-bit process (InsydeDCHU.dll is x64).")
                folder = os.path.dirname(cand)
                try:
                    self._dir_handle = os.add_dll_directory(folder)
                except (AttributeError, OSError):
                    self._dir_handle = None
                lib = ctypes.CDLL(cand)
                fn = None
                used = None
                for name in EXPORTS:
                    try:
                        fn = getattr(lib, name)
                        used = name
                        break
                    except AttributeError:
                        continue
                if fn is None:
                    raise DchuError("InsydeDCHU.dll does not export SetDCHU_Data.")
                fn.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int]
                fn.restype = ctypes.c_int
                self._lib, self._fn, self.path, self.export = lib, fn, cand, used
                self.last_error = None
                return True
            except (OSError, DchuError) as exc:
                last = f"{cand}: {exc}"
                self._lib = self._fn = None
                continue
        self.last_error = last
        return False

    def unload(self) -> None:
        self._fn = None
        self._lib = None
        if self._dir_handle is not None:
            try:
                self._dir_handle.close()
            except OSError:
                pass
            self._dir_handle = None

    # ---------------------------------------------------------------------- packets
    def send(self, packet) -> int:
        if self._fn is None:
            raise DchuError(self.last_error or "Keyboard driver not loaded.")
        buf = (ctypes.c_ubyte * 4)(*[int(b) & 0xFF for b in packet])
        result = self._fn(KEYBOARD_CMD, buf, 4)
        self.last_result = result
        return result

    def power(self, on: bool) -> int:
        return self.send(PKT_ON if on else PKT_OFF)

    def set_color(self, r: int, g: int, b: int) -> int:
        i = ORDERS.get(self.order, ORDERS["GRB"])
        rgb = (r, g, b)
        return self.send((rgb[i[0]], rgb[i[1]], rgb[i[2]], 0xF0))

    def set_brightness(self, level: int) -> int:
        return self.send((max(0, min(255, int(level))), 0, 0, 0xF4))

    def set_mode(self, mode: int) -> int:
        return self.send((0, 0, 0, mode & 0xFF))

    # ------------------------------------------------------------------ diagnostics
    def probe(self) -> dict:
        """Send a harmless no-op-ish packet and report the driver's answer."""
        if not self.available:
            return {"ok": False, "error": self.last_error or "not loaded"}
        try:
            res = self.set_brightness(255)
            return {"ok": True, "result": res, "path": self.path, "export": self.export}
        except Exception as exc:  # noqa: BLE001 - report anything to the UI
            self.last_error = str(exc)
            return {"ok": False, "error": str(exc)}
