# ethio-cal

A native-feeling **Ethiopian Calendar** TUI, status bar JSON module, and desktop notification integration built for **Omarchy OS** (Arch Linux + Hyprland + Quickshell).

All Ethiopian calendar math—13-month generation (*Pagume* 5/6-day leap years), Ethiopian↔Gregorian conversion, Ge'ez numerals, *Bahire Hasab*, holidays, fasting periods (*Tsome*), and traditional 12-hour Ethiopian time—delegates to [`kenat`](https://pypi.org/project/kenat/).

## Features

- **Keyboard-first Textual TUI**
  - Uses Textual's `ansi-dark` theme with transparent backgrounds so it inherits all 24+ Omarchy system themes and terminal transparency automatically (zero hardcoded hex colors).
  - Header with current Ethiopian date (Amharic, Ge'ez numerals, English), corresponding Gregorian date, and live Ethiopian 12-hour clock alongside local 24-hour time.
  - Monday-first 7-column monthly grid displaying primary Ethiopian day numbers, secondary Gregorian day numbers, and markers for today (`◆`), holidays (`★`), fasting days (`◌`), and saved events (`●`).
  - Side panel showing holidays, fasting periods (*Tsome*, including Wed/Fri *Tsome Dihnet*), saved events for the selected date, and an annual *Bahire Hasab* summary.
  - Modals for adding events (with optional reminder toggle/time), confirming deletion, and jumping/converting between Ethiopian and Gregorian dates with live preview.
- **Local Event Storage**
  - SQLite database stored at `~/.local/share/ethio-cal/events.db` (honors `XDG_DATA_HOME` and `ETHIO_CAL_DB`).
- **Status Bar Companion (`ethio-cal --bar`)**
  - Emits single-line UTF-8 JSON (`text`, `tooltip`, `class`) compatible with Waybar and Quickshell custom modules.
  - Never imports `textual` so bar polling stays fast and lightweight.
- **Omarchy OS Integration (`deploy/`)**
  - Hyprland floating window rules (`850x600`, centered, class `org.omarchy.ethio-cal`) in both native Omarchy Lua (`deploy/hyprland-ethio-cal.lua`) and classic `.conf` (`deploy/hyprland-ethio-cal.conf`), bound to the conflict-free **`SUPER + ALT + C`** (`SUPER + C` is reserved for "Universal copy" in Omarchy 4.6.3).
  - `systemd --user` service and daily timer calling `notify-send` for upcoming Ethiopian holidays and saved event reminders.

## Requirements

- Python `>=3.12`
- `noto-fonts` (or another Ethiopic font for Ge'ez script rendering)
- `libnotify` (`notify-send`) for desktop notifications

## Installation

```bash
git clone https://github.com/Natyz72/ethio-cal.git
cd ethio-cal
./deploy/install.sh
```

`install.sh` sets up `.venv`, installs `ethio-cal` in editable mode, symlinks `.venv/bin/ethio-cal` to `~/.local/bin/ethio-cal`, checks for Ethiopic fonts and `notify-send`, and prints opt-in commands without modifying `~/.config/hypr/`.

## Usage

```bash
# Launch the TUI
ethio-cal

# Output single-line JSON for Waybar / Quickshell
ethio-cal --bar

# Preview upcoming holiday & reminder notifications without sending them
ethio-cal --notify --dry-run --days-ahead 10

# Send desktop notifications (default lookahead: 3 days)
ethio-cal --notify
```

### Sample `--bar` Output

```json
{"text":"ታህሳስ ፲፱","tooltip":"ሰኞ, ታህሳስ 19 2019 (ታህሳስ ፲፱ ፳፻፲፱)\nMonday, Tahsas 19 2019 (E.C.)\nMonday, December 28, 2026\nTime: ፱:፫ ጠዋት (09:03 day) · 15:03\nFasting: Fast of the Prophets (Tsome Nebiyat)","class":"fasting"}
```

## TUI Keybindings

| Key | Action |
| --- | --- |
| `h` / `j` / `k` / `l` or Arrow keys | Move across days (wraps across month and *Pagume* boundaries) |
| `[` / `]` | Previous / next Ethiopian month |
| `t` | Jump to today |
| `a` | Add event modal (title, notes, optional reminder & time) |
| `n` | Cycle through events when a date has multiple entries |
| `d` | Delete selected event (`y` / `n` confirmation modal) |
| `g` | Go to Date / Convert Date modal (Ethiopian ↔ Gregorian) |
| `q` | Quit |

## Omarchy & Waybar Setup

### Hyprland Floating Window & Keybind (`SUPER + ALT + C`)

- **Omarchy 4.x (Lua):** copy `o.window(...)` from `deploy/hyprland-ethio-cal.lua` into `~/.config/hypr/hyprland.lua` and `o.bind(...)` into `~/.config/hypr/bindings.lua`, then run:
  ```bash
  hyprctl reload && hyprctl configerrors
  ```
- **Classic `.conf` (Hyprland v0.42–v0.54+):** source `deploy/hyprland-ethio-cal.conf`.

### Daily Notifications (`systemd --user`)

```bash
mkdir -p ~/.config/systemd/user
cp deploy/ethio-cal-notify.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ethio-cal-notify.timer
```

### Waybar Module

See `deploy/waybar-module.jsonc` for a copy-paste `custom/ethio-cal` snippet.

## Development & Tests

```bash
.venv/bin/pytest -v
```

Latest verification: `28 passed` across:
- `tests/test_core_engine.py` — leap years, *Pagume* validation, round-trip conversion, Ge'ez numerals, *Bahire Hasab*, holidays, *Tsome*, 12-hour time, and SQLite CRUD.
- `tests/test_tui_app.py` — ANSI-only hex audit, headless Textual pilot navigation, add/delete modals, and Ethiopian↔Gregorian jump modal.
- `tests/test_bar_widget.py` — single-line JSON output, holiday CSS class, lazy `textual` import check, and `--notify --dry-run`.

## Project Structure

```text
ethio-cal/
├── src/ethio_cal/             # Application package (calendar engine, SQLite DB, TUI, bar widget, CLI)
├── deploy/                    # Hyprland configs, systemd units, Waybar snippet, install.sh
├── tests/                     # pytest unit & headless Textual pilot suite
├── pyproject.toml             # Package metadata & dependencies
└── README.md
```
