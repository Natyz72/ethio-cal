#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${PROJECT_DIR}/.venv"
BIN_DIR="${HOME}/.local/bin"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
DATA_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/ethio-cal"

echo "==> Installing ethio-cal from ${PROJECT_DIR}"

# 1. Verify Python 3.12+
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Python 3.12+ first." >&2
  exit 1
fi
python3 - <<'PY'
import sys
if sys.version_info < (3, 12):
    raise SystemExit(f"ERROR: Python 3.12+ required, found {sys.version.split()[0]}")
print(f"    Python OK: {sys.version.split()[0]}")
PY

# 2. Create/reuse .venv and install package + runtime dependencies
if [[ ! -d "${VENV_DIR}" ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv "${VENV_DIR}" --python python3
  else
    python3 -m venv "${VENV_DIR}"
  fi
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python "${VENV_DIR}/bin/python" -e "${PROJECT_DIR}"
else
  "${VENV_DIR}/bin/pip" install --upgrade pip
  "${VENV_DIR}/bin/pip" install -e "${PROJECT_DIR}"
fi

# 3. Ensure data dir and ~/.local/bin symlink exist
mkdir -p "${DATA_DIR}" "${BIN_DIR}"
ln -sf "${VENV_DIR}/bin/ethio-cal" "${BIN_DIR}/ethio-cal"
echo "    Linked ${BIN_DIR}/ethio-cal -> ${VENV_DIR}/bin/ethio-cal"

case ":${PATH}:" in
  *":${BIN_DIR}:"*) ;;
  *)
    echo "    WARN: ${BIN_DIR} is not on PATH. Add it in ~/.bashrc."
    ;;
esac

# 4. Check Ethiopic font (noto-fonts / Noto Sans Ethiopic)
if command -v fc-list >/dev/null 2>&1 && fc-list :lang=am | grep -qi "ethiop"; then
  echo "    Ethiopic font OK:"
  fc-list :lang=am family | sort -u | head -n 3 | sed 's/^/      - /'
else
  echo "    WARN: No Ethiopic font detected for Ge'ez rendering."
  echo "          Install with: omarchy pkg add noto-fonts"
fi

# 5. Check notify-send availability
if command -v notify-send >/dev/null 2>&1; then
  echo "    notify-send OK: $(command -v notify-send)"
else
  echo "    WARN: notify-send not found (install libnotify for desktop alerts)."
fi

# 6. Print non-destructive OS integration steps
cat <<EOF

==> Next Steps (manual opt-in; existing configs were NOT modified)

1. Enable daily desktop notifications (systemd --user):
   mkdir -p "${SYSTEMD_USER_DIR}"
   cp "${SCRIPT_DIR}/ethio-cal-notify.service" "${SCRIPT_DIR}/ethio-cal-notify.timer" "${SYSTEMD_USER_DIR}/"
   systemctl --user daemon-reload
   systemctl --user enable --now ethio-cal-notify.timer

2. Add floating 850x600 window rule & conflict-free keybind (SUPER + ALT + C):
   - Omarchy 4.x (Lua): copy snippets from ${SCRIPT_DIR}/hyprland-ethio-cal.lua
     into ~/.config/hypr/hyprland.lua and ~/.config/hypr/bindings.lua, then run:
       hyprctl reload && hyprctl configerrors
   - Classic Hyprland .conf: source ${SCRIPT_DIR}/hyprland-ethio-cal.conf

3. Test commands:
   ethio-cal                           # Launch TUI
   ethio-cal --bar                     # Single-line JSON for Waybar / Quickshell
   ethio-cal --notify --dry-run        # Preview upcoming holiday/event alerts
EOF
