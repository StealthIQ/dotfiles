#!/usr/bin/env python3
"""Show the currently active Hyprland keybinds in a searchable, categorized fuzzel list.

Only binds for the *current* submap are shown. Hyprland binds in other submaps
are not reachable, and mixing them into the list is misleading. Descriptions
come from the Lua config (trailing comment, `description=`, or command) and are
humanized before display.

Debug: BINDINGS_JSON=/path/to/binds.json ./keybinds-cheatsheet.py
"""

import json
import os
import re
import subprocess
from pathlib import Path

CONFIG_FILES = [
    Path.home() / ".config/hypr/custom/keybinds.lua",
    Path.home() / ".config/hypr/custom/private/init.lua",
    Path.home() / ".config/hypr/hyprland/keybinds.lua",
]
MOD_BITS = [
    (64, "SUPER"),
    (4, "CTRL"),
    (8, "ALT"),
    (1, "SHIFT"),
    (16, "HYPER"),
    (32, "META"),
]
MOD_ORDER = {name: i for i, (_, name) in enumerate(MOD_BITS)}
BIND_START = re.compile(r'hl\.bind\(\s*"([^"]+)"')
SKIP_KEYS = {"super_l", "super_r"}

# Groups in display order; first matching group wins.
CATEGORY_KEYWORDS = [
    ("lid", "suspend", "lock", "sleep", "power off", "poweroff", "systemctl", "shutdown"),
    ("window", "focus previous", "focus window", "maximize", "fullscreen", "border", "float"),
    ("workspace", "scratchpad"),
    ("screenshot", "ocr", "screen to text", "record"),
    ("open ", "toggle", "reload", "edit ", "launcher", "video", "settings", "vmware", "opencode"),
    ("track", "media", "play", "volume", "mute"),
    ("clipboard", "cliphist"),
    ("voice", "transcribe", "dictate", "earbuds", "prompt", "clean system"),
    ("brightness", "waybar", "quickshell", "overlay", "dpms", "monitor", "zoom", "split ratio"),
]

# Fuzzel uses a proportional font by default, which makes padding-based columns
# ragged. The list is rendered in a monospace font so keys line up.
LIST_FONT = "JetBrains Mono:size=9"
MAX_DESCRIPTION = 52
MAX_LINES = 20

# Hyprland reports raw keysym names; show the symbols people actually recognise.
KEY_ALIASES = {
    "mouse:272": "LMB",
    "mouse:273": "RMB",
    "mouse:274": "MMB",
    "mouse_up": "Scroll up",
    "mouse_down": "Scroll down",
    "bracketleft": "[",
    "bracketright": "]",
    "period": ".",
    "comma": ",",
    "slash": "/",
    "backslash": "\\",
    "semicolon": ";",
    "apostrophe": "'",
    "minus": "-",
    "equal": "=",
    "space": "Space",
    "return": "Enter",
    "tab": "Tab",
    "escape": "Esc",
}

# Friendly names for the most common raw commands.
RUN_ALIASES = {
    "kitty": "Open Kitty terminal",
    "dolphin || thunar": "Open file manager",
    "thunar": "Open Thunar file manager",
    "thunar || brave": "Open file manager or browser",
    "brave --incognito": "Open Brave (incognito)",
    "Telegram": "Open Telegram",
    "obsidian": "Open Obsidian",
    "ulauncher-toggle": "Toggle Ulauncher",
    "browseros": "Open BrowserOS",
    "vmware || kitty opencode": "Open VMware / OpenCode",
    "hyprctl reload": "Reload Hyprland config",
    "hyprctl kill": "Kill focused window",
    "playerctl play-pause || mpc toggle": "Play / pause media",
    "playerctl next || mpc next": "Next track",
    "playerctl previous || mpc prev": "Previous track",
    "hyprshot -m output": "Screenshot full screen",
    "hyprshot -m window": "Screenshot window",
    "hyprshot -m region": "Screenshot region",
    "promptforge --professor --sound": "PromptForge (professor mode)",
    "eko-voice start -p nova --mode dictate": "Start voice dictation",
    "eko-voice start -p nova || ~/.config/hypr/custom/private/eko-voice.sh command": "Voice commands",
    "eko-voice stop || bleachbit": "Stop voice / clean system",
}

# Pretty app names used when summarising launch_first_available.sh commands.
APP_NAMES = {
    "kitty": "Kitty terminal",
    "foot": "Foot terminal",
    "alacritty": "Alacritty terminal",
    "wezterm": "WezTerm terminal",
    "konsole": "Konsole terminal",
    "kgx": "GNOME terminal",
    "antigravity": "Antigravity editor",
    "code": "VS Code",
    "codium": "VSCodium",
    "cursor": "Cursor editor",
    "zed": "Zed editor",
    "kate": "Kate editor",
    "gnome-text-editor": "Text editor",
    "emacs": "Emacs",
    "dolphin": "Dolphin file manager",
    "thunar": "Thunar file manager",
    "gnome-system-monitor": "System monitor",
    "wps": "WPS Office",
    "onlyoffice-desktopeditors": "OnlyOffice",
    "libreoffice": "LibreOffice",
    "pavucontrol-qt": "Volume mixer",
    "pavucontrol": "Volume mixer",
    "gnome-control-center": "Settings",
}


def friendly_command(cmd: str) -> str:
    """Summarise a shell command into a short, human-readable label."""
    # launch_first_available.sh "app1" "app2" ... -> Open first app
    if "launch_first_available.sh" in cmd:
        apps = re.findall(r'"([^"]+)"', cmd)
        if apps:
            app = apps[0].split()[0].split("/")[-1]
            return "Open " + APP_NAMES.get(app, app)
    if cmd.startswith("xdg-open"):
        if "illogical-impulse" in cmd:
            return "Edit Illogical Impulse config"
        if "keybinds.lua" in cmd:
            return "Edit Hyprland keybinds"
        return "Open file"
    if "lock-session" in cmd:
        return "Lock screen"
    if cmd.startswith("vicinae") or "vicinae:" in cmd:
        if "clipboard" in cmd:
            return "Vicinae clipboard history"
        if "emoji" in cmd:
            return "Vicinae emoji picker"
        return "Toggle Vicinae launcher"
    if "welcome.qml" in cmd:
        return "Open Quickshell welcome"
    if "killall ydotool" in cmd or ("qs -c ii" in cmd and "killall" in cmd):
        return "Restart Quickshell shell"
    if "movetoworkspace" in cmd:
        return "Move workspace " + ("right" if "r+1" in cmd or "right" in cmd else "left")
    if "poweroff" in cmd:
        return "Power off"
    if "systemctl suspend" in cmd or "loginctl suspend" in cmd:
        return "Suspend system"
    if "grim" in cmd:
        return "Screenshot monitor"
    if "record.sh" in cmd:
        return "Record fullscreen" + (" (with audio)" if "--sound" in cmd else "")
    if "waybar" in cmd or "barToggle" in cmd:
        return "Toggle Waybar / panel"
    if "brightness" in cmd or "brightnessctl" in cmd:
        return "Brightness up" if ("increment" in cmd or "5%+" in cmd) else "Brightness down"
    if "wpctl set-volume" in cmd or "playerctl volume" in cmd:
        return "Volume up" if ("2%+" in cmd or "5%+" in cmd) else "Volume down"
    if "playerctl next" in cmd:
        return "Next track (seek +10%)"
    if "playerctl previous" in cmd or "playerctl prev" in cmd:
        return "Previous track (seek -10%)"
    if "zoom.sh" in cmd:
        return "Zoom in" if "increase" in cmd else "Zoom out"
    if "movetoworkspacesilent special" in cmd:
        return "Send window to scratchpad"
    if "primary-buffer-query.sh" in cmd:
        return "AI: query primary buffer"
    if "eko-voice.sh transcribe" in cmd:
        return "Transcribe voice"
    if "Virtual Machine submap" in cmd:
        return "Enter VM submap"
    if "Urgent notification" in cmd:
        return "Test urgent notification"
    if "Test keybind" in cmd:
        return "Test keybind"
    if "notify-send" in cmd:
        return "Notification"
    return ("Run: " + cmd)[:52] + ("\u2026" if len(cmd) > 46 else "")


def combo_key(text: str) -> tuple[frozenset[str], str]:
    """Normalise "SUPER + SHIFT + F" into ({SUPER, SHIFT}, "f")."""
    parts = [p.strip().upper() for p in text.split("+") if p.strip()]
    return frozenset(parts[:-1]), parts[-1].lower() if parts else ""


def statement_end(src: str, start: int) -> int:
    """Index just past the closing paren of the hl.bind( call at `start`."""
    depth, i, quote = 0, start, None
    while i < len(src):
        ch = src[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(src)


def raw_description(body: str, tail: str) -> str:
    """Pick the best raw description for one bind from its Lua source."""
    if m := re.match(r"\s*--\s*(.+)", tail):
        return m.group(1).strip()
    if m := re.search(r'description\s*=\s*"([^"]+)"', body):
        return m.group(1)
    if m := re.search(r'global\("quickshell:([^"]+)"\)', body):
        return "Quickshell " + re.sub(r"(?<!^)([A-Z])", r" \1", m.group(1)).lower()
    if m := re.search(r'exec_cmd\(\s*"((?:[^"\\]|\\.)*)"', body):
        return "Run: " + m.group(1).replace('\\"', '"')
    if m := re.search(r"hl\.dsp\.([a-z_.]+)\((.*)", body, re.S):
        return m.group(1).replace("window.", "window ") + " " + m.group(2)[:40].strip(" )")
    return "Lua function"


def humanize(text: str) -> str:
    """Turn technical descriptions into short, readable labels."""
    if m := re.fullmatch(r"Run: (.+)", text):
        cmd = m.group(1)
        if cmd in RUN_ALIASES:
            return RUN_ALIASES[cmd]
        if cmd.startswith("~/.config/hypr/custom/scripts/"):
            return "Run " + Path(cmd).name
        return friendly_command(cmd)

    if m := re.fullmatch(r"focus \{ workspace = (\d+) \}", text):
        return f"Go to workspace {m.group(1)}"
    if m := re.fullmatch(r"window move \{ workspace = (\d+) \}", text):
        return f"Move window to workspace {m.group(1)}"
    if m := re.fullmatch(r'focus \{ direction = "(\w+)" \}', text):
        return f"Focus window {m.group(1)}"
    if m := re.fullmatch(r'layout "splitratio ([^"]+)"', text):
        return f"Adjust split ratio ({m.group(1)})"
    if text.startswith("window float"):
        return "Toggle floating window"
    if text.startswith("focus { last"):
        return "Focus previous window"
    if text.startswith("window close"):
        return "Close window"
    if text.startswith("window drag"):
        return "Drag window"
    if text.startswith("window resize"):
        return "Resize window"
    if text.startswith("focus { workspace ="):
        return "Go to workspace " + text.split("=")[1].strip(" }")
    if text.startswith("window move {"):
        return "Move window to workspace " + text.split("=")[1].strip(" }")
    return re.sub(r"\s*\(moved off [^)]*\)", "", text).rstrip()


def parse_config() -> dict[tuple[frozenset[str], str], str]:
    """Map each key combo to its humanized description; first definition wins."""
    found: dict[tuple[frozenset[str], str], str] = {}
    for path in CONFIG_FILES:
        try:
            src = path.read_text()
        except FileNotFoundError:
            continue
        except OSError as err:
            print(f"keybinds-cheatsheet: cannot read {path}: {err}")
            continue
        for match in BIND_START.finditer(src):
            if src[src.rfind("\n", 0, match.start()) + 1 : match.start()].lstrip().startswith("--"):
                continue
            end = statement_end(src, match.start() + len("hl.bind"))
            line_end = src.find("\n", end)
            tail = src[end : line_end if line_end != -1 else len(src)]
            key = combo_key(match.group(1))
            found.setdefault(key, humanize(raw_description(src[match.end() : end], tail)))
    return found


def current_submap() -> str:
    """Return the active submap name; Hyprland calls the root submap "default"."""
    out = subprocess.run(["hyprctl", "submap"], capture_output=True, text=True, check=True).stdout.strip()
    return "" if out == "default" else out


def active_binds() -> list[tuple[frozenset[str], str, str]]:
    """Return (mods, key, label) for binds reachable in the current submap."""
    override = os.environ.get("BINDINGS_JSON")
    if override:
        raw = Path(override).read_text()
    else:
        raw = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True, check=True).stdout
    active = "" if override else current_submap()
    seen: set[tuple[frozenset[str], str]] = set()
    result = []
    for bind in json.loads(raw):
        if bind.get("mouse") or not bind.get("key"):
            continue
        if bind.get("submap", "") != active:
            continue
        key = bind["key"].lower()
        if key in SKIP_KEYS or key.startswith("code:"):
            continue
        mods = frozenset(name for bit, name in MOD_BITS if bind["modmask"] & bit)
        ident = (mods, key)
        if ident in seen:
            continue
        seen.add(ident)
        result.append((mods, key, bind["key"]))
    return result


def categorize(text: str) -> int:
    """Return the display group index for a description."""
    lower = text.lower()
    for index, keywords in enumerate(CATEGORY_KEYWORDS):
        if any(word in lower for word in keywords):
            return index
    return len(CATEGORY_KEYWORDS)


def format_combo(mods: frozenset[str], label: str) -> str:
    parts = sorted(mods, key=MOD_ORDER.get)
    key = KEY_ALIASES.get(label.lower(), label)
    parts.append(key.upper() if len(key) == 1 else key)
    return " + ".join(parts)


def natural_key(text: str) -> tuple:
    """Sort digit-containing combos numerically (SUPER + 2 before SUPER + 10)."""
    return tuple(int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text))


def build_rows() -> list[str]:
    """Render the aligned shortcut rows, grouped then sorted within each group."""
    descriptions = parse_config()
    entries: list[tuple[int, tuple, str, str]] = []
    for mods, key, label in active_binds():
        text = descriptions.get((mods, key), "no description")
        if len(text) > MAX_DESCRIPTION:
            text = text[: MAX_DESCRIPTION - 1].rstrip() + "\u2026"
        cat_index = categorize(text)
        combo = format_combo(mods, label)
        entries.append((cat_index, natural_key(combo), combo, text))
    entries.sort()

    key_width = max((len(combo) for _, _, combo, _ in entries), default=10)
    rows = [f"{combo:<{key_width}}   {text}" for _, _, combo, text in entries]
    return rows


def main() -> None:
    """Build the list and show it in fuzzel."""
    if subprocess.run(["pkill", "-x", "fuzzel"]).returncode == 0:
        return  # second press closes the list

    rows = build_rows()
    total = len(rows)
    submap = "default" if os.environ.get("BINDINGS_JSON") else (current_submap() or "default")

    header = f"{total} shortcuts  \u00b7  SUPER + / to close"
    if submap != "default":
        header += f"  \u00b7  submap {submap}"
    width = min(max((len(row) for row in rows), default=40) + 8, 96)

    subprocess.run(
        [
            "fuzzel",
            "--dmenu",
            "--font", LIST_FONT,
            "--prompt", "> ",
            "--placeholder", "search",
            "--mesg", header,
            "--width", str(width),
            "--lines", str(min(len(rows), MAX_LINES)),
            "--match-mode", "fzf",
        ],
        input="\n".join(rows),
        text=True,
    )


if __name__ == "__main__":
    main()
