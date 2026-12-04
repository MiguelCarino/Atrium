# Atrium

A complete desktop on [Hyprland](https://hyprland.org) for Fedora: the bar,
the panels, notifications, a launcher, a dock or a Windows-style taskbar (off
until you turn it on in Settings; with either one on, the top bar can go too),
a Settings app for every part of it,
desktop themes that restyle everything at once, and a set of local, private
smart features (an assistant, voice typing, spoken replies, background tasks,
a nightly health checkup and more). Nothing leaves the machine unless you
turn on a feature that says it does.

Made for Fedora 44 or newer (Hyprland 0.56+, Lua config): 44, 45 and rawhide, on
Workstation (GNOME), KDE Plasma, COSMIC or a minimal install. The atomic editions
(Silverblue, Kinoite, COSMIC Atomic) are not supported: `install.sh` installs with dnf.
It then offers to remove the desktop that was there (GNOME, KDE Plasma, COSMIC, Xfce...)
for a Hyprland-only machine: default no (`--replace-desktop` makes it yes). Atrium's
packages and the system's essentials are marked user-installed first, the removal is
previewed and refused if it would take any of them, and greetd + tuigreet replace the
old login screen; from a running session it is done at the next reboot. Kept, the
other desktop's login screen (GDM, SDDM, cosmic-greeter) lists "Hyprland (uwsm-managed)".

## Requirements

| | Needed | Notes |
|---|---|---|
| System | Fedora 44 or newer (not an atomic edition), a user that may use `sudo` | rpmfusion (free + nonfree) is enabled by `install.sh`, and Fedora's `ffmpeg-free` swapped for its `ffmpeg`; Hyprland comes from the copr `lionheartp/Hyprland` |
| Disk | about 6 GB | packages ~3 GB, the themes' wallpapers and sounds ~1 GB, the build tools; the optional smart extras 2-5 GB more; local models 2-20 GB each |
| RAM | 8 GB; 16 GB or more for local AI models | |
| Graphics | any card Hyprland runs on: NVIDIA, AMD or Intel | `install.sh` installs only what your card needs: the NVIDIA driver (`akmod-nvidia`) on NVIDIA, VA-API video encoding on AMD and Intel |
| Graphics memory | 2-5 GB free for small local models, 8 GB or more for the bigger ones | only for local AI; without a card of its own, models run on the CPU, slowly |
| Optional | a webcam (presence, gestures), a microphone (voice typing, voice commands), a phone with [KDE Connect](https://kdeconnect.kde.org) (phone handoff) | each feature stays off until you turn it on |

What works less well without some of it:

- **No graphics card of its own** (or the NVIDIA card on nouveau): screen
  recording and instant replay encode on the CPU (x264, 30 fps); the bar's GPU
  pill is hidden and Railguard does not watch graphics memory; local models
  and voice typing run on the CPU.
- **No [llama.cpp](https://github.com/ggml-org/llama.cpp)** (`llama-server`,
  which install.sh installs: `sudo dnf install llama-cpp`) **or no model in
  it**: the assistant, voice commands, asking about the screen and the
  written summaries (daily brief, journal) have no model to ask and say so.
  Everything else -- the desktop, themes, voice typing, spoken replies, the
  camera features, recording, Railguard -- works without it.
- **No battery** (a desktop PC): nothing of the laptop side shows -- no
  Settings > Battery page, no battery triggers in Automations, no battery
  saver -- and the idle timings stay "never" until you pick some.

On a laptop, Settings > Battery has the charge, health and draw, the battery
saver (power-saver profile, no blur, shadows or animations, still wallpaper;
SUPER+SHIFT+B, or by itself when low or unplugged), the low-battery warnings
and a charge limit (60-100%, where the firmware has the switch; its root side
is `system/charge-limit/install.sh`, which `install.sh` runs). The brightness
keys and the idle dim move the built-in panel's real backlight, a first
install gets idle timings that dim, lock, blank and sleep, and the
background daemons check less often while on battery.

### Dependencies per platform

| | Install and run | Tests |
|---|---|---|
| **Linux** | Fedora 44+ (not an atomic edition) and `git`: `install.sh` installs the rest (rsync, curl, python3, the dnf copr plugin, rpmfusion, the copr `lionheartp/Hyprland`, `packages/dnf.txt`, the card's driver); `extras/setup-extras.sh` puts the smart features' models in Python venvs | Python 3 only (stdlib `unittest`), on an installed desktop |
| **macOS** | not supported: a Linux desktop | not supported |
| **Windows** | not supported: a Linux desktop | not supported |

```
# Fedora 44+ (Workstation, KDE Plasma, COSMIC or minimal)
sudo dnf install git
```

Debian and Ubuntu are not supported: `install.sh` installs with dnf, from Fedora's and rpmfusion's packages.

## Install

```sh
git clone https://github.com/MiguelCarino/Atrium ~/Atrium
~/Atrium/install.sh            # asks before each optional step
~/Atrium/install.sh --dry-run  # only print the steps
```

Removing the old desktop is opt-in. `install.sh` asks, and the default
answer is no, so `install.sh --yes` alone keeps GNOME / KDE Plasma / COSMIC
next to Hyprland. Add `--replace-desktop` to make the default yes (with
`--yes`, it is removed after the preview), or `--keep-desktop` to never be
asked. [SimpleSetup](https://setup.carino.systems)'s "carino-hyprland" choice
passes `--replace-desktop` and asks before it runs.

It installs the packages, copies the desktop into `~/.config` (anything of
yours it would replace is copied to `~/.local/share/atrium/backup-<date>/`
first), asks where your projects live, builds the plugins, icons, wallpapers
and sounds, and turns on the services. Then log out and pick
**Hyprland (uwsm-managed)** at the login screen. The first login opens a
short welcome: pick a theme, check the screens and the microphone, turn the
smart features on or off (`~/.config/hypr/scripts/welcome.py` shows it again).

To undo it, `~/Atrium/uninstall.sh --dry-run` shows what it would put back:
it restores the backups above (each path from the oldest backup, the copy
made before Atrium first touched it), moves Atrium's files aside rather than
deleting them, and leaves the packages installed.

First steps after logging in:

| | |
|---|---|
| **SUPER+I** | Settings: every page, searchable |
| `~/.config/hypr/scripts/dock.py set top_bar on` | the top bar back, if you switched it off (Settings > Bar & toolbox > Dock & taskbar); it also comes back by itself whenever the dock or taskbar stops |
| **SUPER+CTRL+I** | Settings > Smart desktop: every smart feature, and what may use your camera, microphone, screen and clipboard |
| **SUPER+F1** | every shortcut |
| `~/.config/hypr/scripts/monitors-capture.py` | once your screens are arranged (Settings > Displays): remembers them for this machine |

The smart features that hear, speak or see need models (2-5 GB):
`extras/setup-extras.sh` (install.sh offers it). The ones that use the camera
ship **off**. Local language models run in
[llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server`: one
server for all of them (`llama-server.service`, a user unit started at login,
at http://127.0.0.1:8080 with the OpenAI API), over GGUF models from Hugging
Face in `~/.local/share/llama.cpp/models`. Download them in the LLM chat
window's model manager (or the launcher's `?get qwen`), and pick them in
Settings > AI & models, which shows which ones fit your card's memory (any
vendor) next to what is already on it. Fedora's `llama-cpp` package runs on
the CPU and on AMD cards (ROCm); for another card, put a `llama-server` built
for it in `~/.local/bin` and the desktop uses that one. Another llama-server
(a home server's) can serve instead: Settings > AI & models, Engine. LM Studio
keeps working as an extra where it is already set up.

## What is where

| Path | What |
|---|---|
| `home/.config/hypr/` | Hyprland (Lua config: `hyprland.lua` is the index, `lua/` one module per concern), hypridle, hyprlock, the scripts, the Settings app (`scripts/settings.py`, `scripts/settings_pages/`), the tests |
| `home/.config/waybar/` | the bar, its pills and panels |
| `home/.config/themes/` | desktop themes (`scripts/theme.py`) |
| `home/.config/{mako,wofi,uwsm,autostart,systemd/user,qt5ct,qt6ct}` | notifications, launcher, session, services, Qt colours |
| `home/.local/share/nautilus-python/extensions/` | Files (Nautilus): Open in Terminal, Open in Text Editor, Set as Wallpaper, Ask the Local Model, Copy Path / URI, and a Git column with emblems; the logic is `scripts/nautilus_actions.py`. Loads when Nautilus starts (`nautilus -q` closes it) |
| `packages/` | Fedora packages, repositories, the services install.sh enables |
| `system/` | the root-side pieces (cpu-power, railguard's SysRq keys, the greetd login screen, a hybrid laptop's NVIDIA power saving, a touchpad re-probe at boot, a watchdog for its I2C bus and `touchpad-fix` to run by hand, a laptop battery's charge limit) |
| `install.sh`, `uninstall.sh` | set it up; put back what it replaced |
| `extras/` | the smart features' models |

## Yours, not the desktop's

Some files belong to one person and are never in this repo; keep them in your
own dotfiles:

| File | What |
|---|---|
| `~/.config/hypr/lua/hosts/<hostname>.lua` | this machine's screens (`monitors-capture.py` writes it) |
| `~/.config/hypr/desktop.conf` | your folders: projects, dotfiles repo |
| `~/.config/hypr/contexts.json` | your project contexts |
| `~/.config/hypr/hypridle.conf` | your idle timings (Settings > Power & lock); the shipped one is all "never", and a reinstall keeps yours |
| `~/.config/hypr/workhours.conf` | work hours, an optional feature that is off until you set it up (Settings > Timers & alarms): a bar badge with the time left in your working day, and a git hook that keeps work time and your own projects apart |
| `~/.config/hypr/region.conf`, `emergency.conf` | your weather place and where alerts are for (both start from your time zone's city) |
| `~/.config/hypr/folder-access.json` | the folders you let the AI features read |
| `~/Pictures/Wallpapers/` | your wallpapers |

## Tests

```sh
~/.config/hypr/tests/run.sh
```

## Maintainers

`./sync.sh` copies a running install back into the repo, leaving the
personal files above out and refusing to stage anything that still contains
your home path, your git name or email, or a word from `.personal-words`
(not committed). `./sync.sh --commit` also runs the tests, commits and pushes.

## Licence

Atrium is free software under the GNU General Public License, version 3 or
(at your option) any later version: see `LICENSE`.

Not covered by that licence, and kept under their own:

- the fonts in `home/.local/share/fonts/` (SIL Open Font License and others;
  each folder has its licence file next to the fonts)
- `home/.config/hypr/scripts/hyprview.patch`, a change to
  [hyprview](https://github.com/yz778/hyprview) (MIT)

The cube plugin, [hypr-cube](https://github.com/dmty/hypr-cube), is built
from its upstream source as it is: it has no licence yet, so Atrium's local
changes to it (per-monitor faces, floating windows in front of the cube, live
video on the faces, spinning straight to a workspace) are not published here.
