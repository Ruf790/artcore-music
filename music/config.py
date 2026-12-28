"""Settings in %APPDATA%\\ArtCoreMusic\\config.json, the playlist session in session.json.
A portable.ini next to the exe keeps everything in .\\Data instead."""
from __future__ import annotations

import copy
import json
import os
import sys

DEFAULTS = {
    "language":      "ru",
    "theme":         "dark",        # the skin: dark | light | paper | mint | sakura (themes.py)
    "volume":        80,
    "muted":         False,
    "single_window": True,          # files opened from Explorer go to the running player
    "on_top":        False,
    "resume":        True,          # playlist, track and position come back on the next start
    "resume_play":   False,         # ...and keep playing (not paused)
    "tray":          False,         # an icon in the notification area
    "close_to_tray": False,         # ✕ hides the window to the tray
    "notify":        False,         # a tray notification on every new track (when the window is not active)
    "tray_hint_shown": False,
    "smtc":          True,          # Windows media controls: the card with the cover over the volume flyout
    "repeat":        "off",         # off | all | one
    "shuffle":       False,
    # sound
    "eq":            [0] * 10,      # equalizer, dB per band (audio.BANDS)
    "eq_preset":     "flat",
    "channels":      "auto",        # auto (as set in Windows) | 5.1 (7.1 is mixed down) | stereo
    "upmix":         False,         # stereo → 5.1 (ffmpeg surround)
    "center_db":     0.0,           # centre level, dB
    "lfe_db":        0.0,           # subwoofer level, dB
    "replaygain":    "album",       # album | track | off
    "rg_preamp":     0.0,
    "rg_clip":       True,          # lower the gain instead of clipping
    "crossfade":     0,             # seconds, 0 = gapless
    "xfade_album":   True,          # no crossfade between tracks of the same album (keep it gapless)
    "audio_device":  "auto",
    "audio_exclusive": False,       # WASAPI exclusive mode (bypasses the Windows mixer and its effects)
    "samplerate":    0,             # output sample rate, 0 = as the file
    "fade_pause":    0,             # ms of fade on pause / resume, 0 = off
    # playlist
    "follow_playing": True,         # scroll the list to every new track
    "search_path":   True,          # the search also looks in folder names
    "search_clear_on_play": False,  # playing a found track clears the search
    "row_size":      "normal",      # compact | normal | large
    "row_details":   True,          # 2.1: the format line under the title (FLAC · 44.1 kHz · 1049 kbps · 30.8 MB)
    "hidden_cols":   [],            # playlist columns switched off: n | artist | album | len | fav
    "confirm_clear": True,
    "skip_dups":     True,          # files already in the playlist are not added again
    # playback
    "seek_step":     5,             # ← / →, seconds
    "seek_step_big": 30,            # Shift + ← / →
    "volume_step":   5,
    "prev_restart":  3,             # ⏮ after this many seconds restarts the track (0 = always the previous one)
    "time_remaining": False,
    "waveform":      True,
    "lyrics":        True,          # look for lyrics (.lrc / .txt next to the track, or in its tags)
    "lyrics_show":   True,
    "meters":        True,          # channel level bars under the cover (V = the room view)
    "cover_colors":  True,          # the accent follows the album cover
    "groups":        True,          # playlist groups: albums with a header, radio stations, loose tracks
    "mini_style":    "card",        # the mini player: card | strip
    "mini_opacity":  85,            # %, of its background
    "mini_hover_opaque": True,      # fully opaque under the mouse
    "mini_on_top":   True,          # the lyrics panel under the cover          # the seek bar shows the waveform of the track        # the right time label shows −remaining
    # the phone remote (ArtCore Music Remote for Android)
    "remote":        False,         # the server is on
    "remote_port":   47870,         # TCP (WebSocket); the UDP beacon goes to 47871
    "remote_code":   "",            # the 4-digit pairing code (made on the first start)
    "remote_devices": [],           # paired phones: id, name, token hash, dates, last address
    "remote_id":     "",            # this PC for the phones (stays the same)
    "remote_fw":     None,          # the firewall rule was added (True) / refused (False) / not asked
    # window
    "media_keys":    True,          # global ⏮ ⏯ ⏭ keys of the keyboard
    "check_updates": True,
    "last_update_check": 0,
    "update_notified": "",
    "geometry":      "",
    "splitter":      [],
    "mini_geometry": [],
    "last_dir":      "",
    "columns":       [],            # playlist column widths
    # 1.8.2
    "sound_exe":     "",            # ArtCoreSound.exe when it is not where the registry says («Open in ArtCore Sound»)
    # 2.0
    "speed":         1.0,           # playback speed 0.5–2.0, the pitch stays (scaletempo2)
    "balance":       0,             # -100 (left) … +100 (right): the front left / right only
    "mono":          False,         # front left + right mixed to mono
    "fx_bass":       0,             # bass boost, dB (0 = off)
    "fx_wide":       0,             # stereo widening, % (stereo files)
    "fx_reverb":     "off",         # off | room | hall
    "fx_echo":       False,
    "meters_style":  "bars",        # under the cover: bars (channel levels) | spectrum
    "watch_folders": True,          # playlists made from folders are updated from them at the start (F5 by hand)
}


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_portable() -> bool:
    return os.path.isfile(os.path.join(app_dir(), "portable.ini"))


def data_dir() -> str:
    override = os.environ.get("ARTCORE_MUSIC_DATA")          # tests
    if override:
        path = override
    elif is_portable():
        path = os.path.join(app_dir(), "Data")
    else:
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
        path = os.path.join(base, "ArtCoreMusic")
    os.makedirs(path, exist_ok=True)
    return path


def _path(name: str = "config.json") -> str:
    return os.path.join(data_dir(), name)


def _read(name: str):
    try:
        with open(_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(name: str, data) -> None:
    path = _path(name)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
    except OSError:
        pass


def load() -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    saved = _read("config.json")
    if isinstance(saved, dict):
        cfg.update({k: v for k, v in saved.items() if k in DEFAULTS})
    if cfg.get("language") not in ("ru", "en"):
        cfg["language"] = "ru"
    from .themes import valid
    cfg["theme"] = valid(cfg.get("theme"))
    if cfg.get("repeat") not in ("off", "all", "one"):
        cfg["repeat"] = "off"
    if cfg.get("channels") not in ("auto", "5.1", "stereo"):
        cfg["channels"] = "auto"
    if cfg.get("replaygain") not in ("album", "track", "off"):
        cfg["replaygain"] = "album"
    if not isinstance(cfg.get("eq"), list) or len(cfg["eq"]) != 10:
        cfg["eq"] = [0] * 10
    if cfg.get("row_size") not in ("compact", "normal", "large"):
        cfg["row_size"] = "normal"
    if not isinstance(cfg.get("hidden_cols"), list):
        cfg["hidden_cols"] = []
    cfg["hidden_cols"] = [c for c in cfg["hidden_cols"] if c in ("n", "artist", "album", "len", "fav", "rating")]
    for key, lo, hi in (("seek_step", 1, 60), ("seek_step_big", 5, 600), ("volume_step", 1, 20),
                        ("prev_restart", 0, 30), ("fade_pause", 0, 2000), ("samplerate", 0, 384000),
                        ("remote_port", 1024, 65535)):
        try:
            cfg[key] = max(lo, min(hi, int(cfg.get(key))))
        except (TypeError, ValueError):
            cfg[key] = DEFAULTS[key]
    for key, lo, hi in (("balance", -100, 100), ("fx_bass", 0, 12), ("fx_wide", 0, 100)):
        try:
            cfg[key] = max(lo, min(hi, int(cfg.get(key))))
        except (TypeError, ValueError):
            cfg[key] = DEFAULTS[key]
    try:
        cfg["speed"] = round(max(0.5, min(2.0, float(cfg.get("speed")))), 2)
    except (TypeError, ValueError):
        cfg["speed"] = 1.0
    if cfg.get("fx_reverb") not in ("off", "room", "hall"):
        cfg["fx_reverb"] = "off"
    if cfg.get("meters_style") not in ("bars", "spectrum"):
        cfg["meters_style"] = "bars"
    if not isinstance(cfg.get("remote_devices"), list):
        cfg["remote_devices"] = []
    return cfg


def save(cfg: dict) -> None:
    _write("config.json", cfg)


def load_session() -> dict:
    s = _read("session.json")
    return s if isinstance(s, dict) else {}


def save_session(session: dict) -> None:
    _write("session.json", session)
