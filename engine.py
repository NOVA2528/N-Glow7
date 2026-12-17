"""N-Glow7 - the 20 fps lighting engine that drives the keyboard."""

from __future__ import annotations

import threading
import time

import effects


class LightingEngine(threading.Thread):
    """Pushes frames to the EC.  One thread owns the DLL, so all calls are serialised."""

    def __init__(self, dchu) -> None:
        super().__init__(daemon=True, name="N-Glow7Engine")
        self.dchu = dchu
        self._lock = threading.Lock()
        self._state: dict = {"effect": "off", "on": False}
        self._active = False
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._dirty = True
        self._power: bool | None = None
        self._mode: int | None = None
        self._last_rgb: tuple[int, int, int] | None = None
        self._last_send = 0.0
        self._test_plan: list[tuple] | None = None
        self.frames = 0
        self.last_error: str | None = None
        self.applied_effect: str | None = None

    # ------------------------------------------------------------------ commands
    def apply(self, state: dict) -> None:
        with self._lock:
            self._state = dict(state)
            self._active = True
            self._dirty = True
        self._wake.set()

    def turn_off(self) -> None:
        with self._lock:
            self._state = {"effect": "off", "on": False}
            self._active = False
            self._dirty = True
        self._wake.set()

    def invalidate(self) -> None:
        with self._lock:
            self._power = None
            self._mode = None
            self._last_rgb = None
            self._dirty = True
        self._wake.set()

    def run_test(self, plan: list[tuple]) -> None:
        """plan: list of (kind, payload) e.g. ('color', (255,0,0)) / ('sleep', 0.4)."""
        with self._lock:
            self._test_plan = list(plan)
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def status(self) -> dict:
        return {
            "frames": self.frames,
            "error": self.last_error,
            "applied": self.applied_effect,
            "active": self._active,
        }

    # ---------------------------------------------------------------------- loop
    def run(self) -> None:
        t0 = time.perf_counter()
        while not self._stop.is_set():
            try:
                if not self.dchu.available:
                    self.last_error = self.dchu.last_error or "InsydeDCHU.dll not loaded"
                    self._sleep(0.5)
                    continue

                with self._lock:
                    plan = self._test_plan
                    if plan is not None:
                        self._test_plan = None
                    state = dict(self._state)
                    active = self._active
                    dirty = self._dirty
                    self._dirty = False

                if plan is not None:
                    self._run_plan(plan)
                    self._power = None
                    self._mode = None
                    self._last_rgb = None
                    continue

                if not active:
                    if self._power is not False:
                        self.dchu.power(False)
                        self._power = False
                        self._mode = None
                        self._last_rgb = None
                    self.last_error = None
                    self._sleep(0.25)
                    continue

                frame = effects.frame_at(state, time.perf_counter() - t0)
                self._push(frame, state)
                self.frames += 1
                self.last_error = None
                self.applied_effect = str(state.get("effect", ""))
                if frame["mode"] == "sw":
                    self._sleep(1.0 / 20.0)
                elif dirty:
                    self._sleep(0.05)
                else:
                    self._sleep(0.25)
            except Exception as exc:  # noqa: BLE001 - never let the thread die
                self.last_error = f"{type(exc).__name__}: {exc}"
                self._power = None
                self._mode = None
                self._last_rgb = None
                self._sleep(0.75)

    def _push(self, frame: dict, state: dict) -> None:
        if frame["mode"] == "off":
            if self._power is not False:
                self.dchu.power(False)
                self._power = False
                self._mode = None
                self._last_rgb = None
            return

        if self._power is not True:
            self.dchu.power(True)
            self._power = True
            self._mode = None
            self._last_rgb = None

        if frame["mode"] == "native":
            mode = int(frame.get("native", 0x30))
            if self._mode != mode:
                self.dchu.set_mode(mode)
                self._mode = mode
                self._last_rgb = None
                level = int(round(max(0.0, min(1.0, float(state.get("brightness", 100)) / 100.0)) * 255))
                self.dchu.set_brightness(level)
            return

        self._mode = None
        rgb = tuple(int(c) for c in frame["rgb"])
        now = time.perf_counter()
        if self._last_rgb is not None and rgb == self._last_rgb:
            return
        if self._last_rgb is not None:
            delta = max(abs(a - b) for a, b in zip(rgb, self._last_rgb))
            if delta < 2 and now - self._last_send < 0.1:
                return
        self.dchu.set_color(*rgb)
        self._last_rgb = rgb
        self._last_send = now

    def _run_plan(self, plan: list[tuple]) -> None:
        for kind, payload in plan:
            if self._stop.is_set():
                return
            if kind == "color":
                self.dchu.power(True)
                self.dchu.set_color(*payload)
            elif kind == "brightness":
                self.dchu.set_brightness(payload)
            elif kind == "off":
                self.dchu.power(False)
            elif kind == "on":
                self.dchu.power(True)
            elif kind == "sleep":
                time.sleep(float(payload))

    def _sleep(self, seconds: float) -> None:
        self._wake.wait(seconds)
        self._wake.clear()
