# N-Glow7

A dark, liquid-glass controller for the single-zone RGB keyboard backlight of the
**Acer Aspire 7 A715-79G** (Clevo NP50RNA platform), shipped as one portable
Windows `.exe`.

![N-Glow7 – Breathing effect in the live keyboard preview](docs/screenshot.png)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![UI: pywebview / WebView2](https://img.shields.io/badge/UI-pywebview%20%2F%20WebView2-00E5FF)
![Platform: Windows 10/11 x64](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-7A5CFF)
![License: MIT](https://img.shields.io/badge/license-MIT-FF2D9A)

## Highlights

- **Live laptop preview** – a stylised Aspire 7 deck (1.51 : 1 footprint, island
  keys, dedicated numpad, inverted-T arrows, fingerprint power button, clickpad
  and palm rest) that renders every effect before it touches the hardware.
- **Hardware-accurate single-zone rendering** by default, with a clearly labelled
  **Per-key concept** toggle so you can see what Wave, Comet and Sparkle *would*
  look like on a per-key keyboard. The concept view is never sent to the laptop.
- **10 software effects driven at ~20 fps** – Static, Breathing, Pulse, Strobe,
  Spectrum, Wave, Sparkle, Comet, Aurora and Off – plus the keyboard's own
  firmware modes (Breathing, Cycle, Strobe).
- **Colours, brightness, speed and depth** with a saturation/value picker, hue
  slider, hex input and quick-colour swatches.
- **Saved profiles**, one-click apply, power-off button and optional
  *Start with Windows*.
- **Tiny and dependency-free on the target PC** – uses the Clevo DCHU driver
  that Acer Control Center already installs; no administrator rights needed.

## The hardware, honestly

The A715-79G keyboard is a **single-zone backlight**: the whole deck shows one
colour at a time (Acer/Control Center advertise 15 static colours). It has no
true per-key RGB. N-Glow7 is built around that limit:

| What you pick | What the keyboard does |
| --- | --- |
| Static colour | Lights the whole deck in that colour |
| Breathing / Pulse / Strobe | Fades or pulses the one colour in time |
| Spectrum / Wave / Aurora | Steps through colours over time (one colour at a time) |
| Sparkle / Comet | Flickers or sweeps the brightness of the one colour (Sparkle also drifts the hue slightly) |
| Firmware modes | Hands over to the keyboard's built-in Breathing / Cycle / Strobe |
| Off | Turns the backlight off |

## Requirements on the laptop

1. Windows 10 or 11 (x64).
2. **Acer Control Center** installed (or the Clevo DCHU driver package), which
   provides `C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll`. N-Glow7 also
   scans the usual install folders and lets you pick the DLL manually from
   **System → Locate driver…**.
3. Microsoft Edge WebView2 Runtime (pre-installed on current Windows 10/11).

If the driver is missing, the app still opens with the full preview UI, shows a
**Driver not found** pill and explains what to do in the System tab. Nothing is
sent to the hardware.

## Install and run

1. Download **`N-Glow7.exe`** from the
   [Releases](../../releases) page (or build it yourself – see below).
2. Put it anywhere you like and double-click it. There is no installer.
3. Pick a colour and an effect in the preview, then press
   **Apply to keyboard**.

> The first launch starts with the backlight untouched (`Driver not found` or a
> preview of the default Breathing effect). Press **Apply to keyboard** when you
> are happy with the look.

## Using N-Glow7

- **Lighting tab** – effect grid, firmware modes, Speed / Depth sliders, quick
  colours, **Apply to keyboard** and the power button (backlight off).
- **Colours tab** – saturation/value picker, hue slider, hex field, 12 swatches
  and the Brightness slider.
- **Profiles tab** – name and save the current look, then apply or delete it
  later. Profiles are stored on this PC.
- **System tab** – driver status and path, colour order, test routines
  (*Colour sweep*, *Flash*, *Brightness*), *Locate driver…*, *Start with
  Windows*, *Data folder*, and the colour-order selector.
- **Title bar** – drag to move, **–** to minimise, **×** to close.

Settings, profiles and the log live in `%APPDATA%\N-Glow7\` (`state.json`,
`N-Glow7.log`).

### Colour order

Clevo DCHU colour packets are sent as `[R, G, B, 0xF0]`, but the LED controller
interprets the first three bytes in a different order depending on firmware.
The default is **GRB**, matching the `KeyLume` reference implementation for this
driver. If the preview colour and the physical keys disagree, change **Colour
order** in the System tab (RGB, RBG, GRB, GBR, BRG, BGR) and press **Apply**.

### Per-key concept mode

The **Per-key concept** chip in the preview header is off by default so the
preview matches real hardware. Turn it on to preview Wave, Comet and Sparkle as
they would look on a multi-zone keyboard. It changes the preview only.

## Build from source

Requires **Python 3.12 (64-bit)** on Windows.

```powershell
# from the N-Glow7 folder
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-build.txt

# run from source (no build needed)
python main.py

# run the engine smoke test (uses a fake driver, no hardware needed)
python test_engine.py

# build the single-file exe -> dist\N-Glow7.exe
.\build.ps1
```

`build.ps1` regenerates the icon with Pillow and calls PyInstaller with:

```powershell
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name N-Glow7 --icon "icon.ico" `
  --add-data "ui;ui" `
  --collect-all webview --collect-all pythonnet --collect-all clr_loader `
  --exclude-module tkinter --exclude-module PIL --exclude-module numpy `
  --exclude-module unittest --exclude-module pydoc --exclude-module test `
  main.py
```

The result is one portable file, `dist\N-Glow7.exe` (~12 MB).

### Continuous builds

`.github/workflows/build.yml` builds the exe on every push and pull request.
Pushing a tag such as `v1.0.0` also attaches `N-Glow7.exe` to a GitHub Release
automatically.

## Project layout

| File | Purpose |
| --- | --- |
| `main.py` | Entry point, frameless window, JS ↔ Python bridge (`boot`, `apply`, `off`, `status`, `test`, `set_order`, `save_profiles`, `locate_dll`, `open_data`, `startup`, `window_action`) |
| `dchu.py` | Locates and loads `InsydeDCHU.dll`, calls `SetDCHU_Data` |
| `effects.py` | Software effect maths (`frame_at`) and firmware mode codes |
| `engine.py` | 20 fps lighting thread, frame dedupe, test sequences, power handling |
| `ui/index.html` | App shell: title bar, rail, preview card, tab panels |
| `ui/style.css` | Liquid-glass theme, RGB underglow, laptop deck artwork |
| `ui/app.js` | Preview renderer, colour picker, effects grid, profiles, System tab |
| `make_icon.py` | Generates `icon.ico` and `icon_1024.png` |
| `test_engine.py` | Engine smoke test with a fake driver |
| `build.ps1` | One-command build script |
| `docs/screenshot.png` | Screenshot used in this README |
| `.github/workflows/build.yml` | CI build + release upload |
| `requirements.txt` / `requirements-build.txt` | Runtime / build dependencies |

## Protocol reference

`SetDCHU_Data(int cmd, byte* data, int len)` with `cmd = 103`:

| Action | 4-byte payload |
| --- | --- |
| Set colour | `[R, G, B, 0xF0]` (sent in the configured colour order) |
| Brightness | `[level, 0, 0, 0xF4]` |
| Firmware Breathing | `[0, 0, 0, 0x30]` |
| Firmware Cycle | `[0, 0, 0, 0x90]` |
| Firmware Strobe | `[0, 0, 0, 0xA0]` |
| Backlight on | `[0, 0x10, 0, 0]` |
| Backlight off | `[0, 0xA0, 0, 0]` |

Based on the publicly documented Clevo DCHU control used by
[`KeyLume`](https://github.com/mayanksaini002/KeyLume).

## Notes and limits

- Hardware output follows the documented protocol and is covered by a
  fake-driver smoke test, but it was **not tested on a physical A715-79G** while
  building this project (the dev machine was a desktop without the Clevo
  driver). Treat the first run on your laptop as the real hardware test and use
  the System tab's test routines.
- Because the keyboard is single-zone, multi-hue effects resolve to one colour
  per frame on the real keys; the preview shows exactly what will be sent.
- N-Glow7 is an unofficial community tool, not affiliated with Acer or Clevo.
- Only Windows x64 is supported (`InsydeDCHU.dll` is 64-bit).

## License

[MIT](LICENSE)
