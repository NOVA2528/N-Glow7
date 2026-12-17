"""N-Glow7 - entry point, window and the JS <-> Python bridge."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import time
import traceback
import winreg

import webview

import dchu as dchu_mod
from engine import LightingEngine

APP_NAME = "N-Glow7"
VERSION = "1.0.0"

user32 = ctypes.windll.user32
user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowW.restype = ctypes.c_void_p
user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_void_p
user32.ReleaseCapture.restype = ctypes.c_int

DEFAULT_STATE = {
    "effect": "breathing",
    "color": "#00e5ff",
    "speed": 1.0,
    "brightness": 78,
    "intensity": 100,
    "order": "GRB",
    "on": False,
}


def resource(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def data_dir() -> str:
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(root, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def log(message: str) -> None:
    try:
        with open(os.path.join(data_dir(), "N-Glow7.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
    except OSError:
        pass


class Api:
    """Public methods here become window.pywebview.api.<name>() in the UI."""

    def __init__(self, engine: LightingEngine, device: dchu_mod.Dchu, window=None) -> None:
        self._engine = engine
        self._device = device
        self._window = window
        self._hwnd = 0
        self._state_path = os.path.join(data_dir(), "state.json")

    # ------------------------------------------------------------------ helpers
    def _hwnd_of_window(self) -> int:
        if self._hwnd:
            return self._hwnd
        handle = 0
        try:
            native = getattr(self._window, "native", None)
            if native is not None and hasattr(native, "Handle"):
                value = native.Handle
                handle = int(value.ToInt64() if hasattr(value, "ToInt64") else value)
        except Exception:  # noqa: BLE001
            handle = 0
        if not handle:
            try:
                handle = user32.FindWindowW(None, APP_NAME) or 0
            except Exception:  # noqa: BLE001
                handle = 0
        self._hwnd = handle or 0
        return self._hwnd

    def _status(self) -> dict:
        return {
            "ok": self._device.available,
            "dll": self._device.path,
            "export": self._device.export,
            "error": self._device.last_error,
            "result": self._device.last_result,
            "engine": self._engine.status(),
            "order": self._device.order,
            "version": VERSION,
            "dataDir": data_dir(),
        }

    # --------------------------------------------------------------------- boot
    def boot(self) -> str:
        saved = {}
        try:
            with open(self._state_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            saved = {}

        if not self._device.available:
            self._device.load()
            log(f"driver: {self._device.path or 'not found'} ({self._device.last_error})")

        state = dict(DEFAULT_STATE)
        state.update(saved.get("state") or {})
        if self._device.order:
            state["order"] = self._device.order

        profiles = saved.get("profiles") or []
        if saved.get("state", {}).get("on"):
            self._engine.apply(state)

        return json.dumps({
            "status": self._status(),
            "state": state,
            "profiles": profiles,
            "deviceName": "Aspire 7 · A715-79G",
        })

    def status(self) -> str:
        return json.dumps(self._status())

    # ------------------------------------------------------------------ lighting
    def apply(self, state_json: str) -> str:
        try:
            state = json.loads(state_json)
        except ValueError:
            return json.dumps({"ok": False, "error": "bad state"})
        state["on"] = True
        if not self._device.available:
            self._device.load()
        self._device.order = str(state.get("order") or self._device.order or "GRB")
        self._engine.apply(state)
        self._persist(state=state)
        time.sleep(0.08)
        status = self._status()
        status["ok"] = bool(self._device.available)
        return json.dumps(status)

    def off(self) -> str:
        self._engine.turn_off()
        self._persist(state={"on": False})
        time.sleep(0.06)
        return json.dumps(self._status())

    def set_order(self, order: str) -> str:
        if order in dchu_mod.ORDERS:
            self._device.order = order
            self._engine.invalidate()
            return json.dumps({"ok": True, "order": order})
        return json.dumps({"ok": False})

    def test(self, kind: str = "sweep") -> str:
        if not self._device.available:
            self._device.load()
        if not self._device.available:
            return json.dumps({"ok": False, "error": self._device.last_error})
        if kind == "identify":
            plan = [("on", None)]
            for _ in range(3):
                plan += [("color", (255, 255, 255)), ("sleep", 0.45), ("off", None), ("sleep", 0.25)]
        elif kind == "brightness":
            plan = [("on", None), ("brightness", 255), ("color", (255, 255, 255)), ("sleep", 0.8),
                    ("brightness", 90), ("sleep", 0.8), ("brightness", 30), ("sleep", 0.8),
                    ("brightness", 255), ("sleep", 0.4)]
        else:
            plan = [("on", None), ("brightness", 255)]
            for rgb in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 170), (0, 229, 255), (255, 255, 255)):
                plan += [("color", rgb), ("sleep", 0.42)]
        self._engine.run_test(plan)
        return json.dumps({"ok": True})

    # -------------------------------------------------------------------- storage
    def _persist(self, state: dict | None = None, profiles=None) -> None:
        current = {}
        try:
            with open(self._state_path, "r", encoding="utf-8") as fh:
                current = json.load(fh)
        except (OSError, ValueError):
            current = {}
        if state is not None:
            merged = dict(current.get("state") or {})
            merged.update(state)
            current["state"] = merged
        if profiles is not None:
            current["profiles"] = profiles
        try:
            with open(self._state_path, "w", encoding="utf-8") as fh:
                json.dump(current, fh, indent=2)
        except OSError as exc:
            log(f"persist failed: {exc}")

    def save_profiles(self, payload_json: str) -> str:
        try:
            payload = json.loads(payload_json)
        except ValueError:
            return json.dumps({"ok": False})
        self._persist(profiles=payload.get("profiles") or [])
        return json.dumps({"ok": True})

    # ------------------------------------------------------------------ utilities
    def locate_dll(self) -> str:
        try:
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                file_types=("Driver library (*.dll)", "All files (*.*)"),
            )
        except Exception as exc:  # noqa: BLE001
            return json.dumps({"ok": False, "error": str(exc)})
        if not result:
            return json.dumps({"ok": False, "cancelled": True})
        path = result[0] if isinstance(result, (list, tuple)) else result
        if self._device.load(str(path)):
            self._engine.invalidate()
            self._engine.apply({"effect": "static", "color": "#00e5ff", "brightness": 60, "on": True, "speed": 1})
            return json.dumps({"ok": True, "path": self._device.path})
        return json.dumps({"ok": False, "error": self._device.last_error})

    def open_data(self) -> str:
        try:
            os.startfile(data_dir())  # noqa: S606 - deliberate
        except OSError as exc:
            return json.dumps({"ok": False, "error": str(exc)})
        return json.dumps({"ok": True})

    def startup(self, enabled: bool = False) -> str:
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as reg:
                if enabled:
                    exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
                    winreg.SetValueEx(reg, APP_NAME, 0, winreg.REG_SZ, f'"{exe}"')
                else:
                    try:
                        winreg.DeleteValue(reg, APP_NAME)
                    except FileNotFoundError:
                        pass
        except OSError as exc:
            return json.dumps({"ok": False, "error": str(exc)})
        return json.dumps({"ok": True, "enabled": bool(enabled)})

    def window_action(self, action: str = "") -> str:
        if self._window is None:
            return json.dumps({"ok": False})
        if action == "drag":
            hwnd = self._hwnd_of_window()
            if hwnd:
                user32.ReleaseCapture()
                user32.SendMessageW(hwnd, 0x00A1, 0x0002, None)
        elif action == "minimize":
            self._window.minimize()
        elif action == "close":
            self._window.destroy()
        return json.dumps({"ok": True})


def single_instance() -> bool:
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\N-Glow7.SingleInstance")
    if not handle:
        return True
    return kernel32.GetLastError() != 183


def main() -> None:
    if not single_instance():
        return

    device = dchu_mod.Dchu()
    device.load()
    log(f"startup - driver={device.path} error={device.last_error}")

    engine = LightingEngine(device)
    engine.start()

    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    width = max(1080, min(1340, sw - 60))
    height = max(720, min(880, sh - 80))

    api = Api(engine, device)
    window = webview.create_window(
        APP_NAME,
        url=resource("ui/index.html"),
        width=width,
        height=height,
        min_size=(980, 660),
        frameless=True,
        shadow=False,  # DWM frame extension turns frameless WebView2 windows black on Windows 10
        easy_drag=False,
        background_color="#05050a",
        js_api=api,
        text_select=False,
    )
    api._window = window

    def on_closed() -> None:
        engine.stop()
        log("closed")

    def on_start() -> None:
        try:
            window.events.closed += on_closed
        except Exception:  # noqa: BLE001
            log(traceback.format_exc())

    try:
        webview.start(on_start, gui="edgechromium", debug=False)
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
        raise
    finally:
        engine.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        log(traceback.format_exc())
        raise
