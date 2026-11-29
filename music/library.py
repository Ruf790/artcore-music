"""Favourites (★) and the play history, in the data folder: favorites.json, history.json.

A track is known by its file and, for a CUE track, its place in the image (path + start) — so a star stays
on the track in every playlist and after a restart."""
from __future__ import annotations

import os
import time

from . import config
from .playlist import Track

HISTORY_MAX = 500


def key(tr: Track) -> str:
    p = tr.path if tr.is_stream else os.path.normcase(os.path.abspath(tr.path))
    return f"{p}|{tr.start:.2f}"


class Favorites:
    def __init__(self):
        raw = config._read("favorites.json")
        self.items: dict[str, dict] = {}
        for d in raw if isinstance(raw, list) else []:
            if isinstance(d, dict) and d.get("path"):
                tr = Track.from_dict(d)
                self.items[key(tr)] = tr.to_dict()

    def has(self, tr: Track) -> bool:
        return key(tr) in self.items

    def set(self, tr: Track, on: bool):
        k = key(tr)
        if on:
            d = tr.to_dict()
            d["added"] = int(time.time())
            self.items[k] = d
        else:
            self.items.pop(k, None)
        self.save()

    def toggle(self, tr: Track) -> bool:
        on = not self.has(tr)
        self.set(tr, on)
        return on

    def tracks(self) -> list[Track]:
        """Newest first."""
        ds = sorted(self.items.values(), key=lambda d: -int(d.get("added", 0)))
        return [Track.from_dict(d) for d in ds]

    def save(self):
        config._write("favorites.json", list(self.items.values()))


class History:
    def __init__(self):
        raw = config._read("history.json")
        self.items: list[dict] = [d for d in (raw if isinstance(raw, list) else []) if isinstance(d, dict)
                                  and d.get("path")]

    def add(self, tr: Track):
        k = key(tr)
        if self.items and self.items[0].get("_key") == k:      # the same track again (repeat): once
            self.items[0]["played"] = int(time.time())
        else:
            d = tr.to_dict()
            d["_key"] = k
            d["played"] = int(time.time())
            self.items.insert(0, d)
            del self.items[HISTORY_MAX:]
        self.save()

    def tracks(self, unique: bool = True) -> list[Track]:
        """Newest first; unique: every track once (its last play)."""
        seen: set[str] = set()
        out = []
        for d in self.items:
            k = d.get("_key", "")
            if unique and k in seen:
                continue
            seen.add(k)
            out.append(Track.from_dict(d))
        return out

    def clear(self):
        self.items = []
        self.save()

    def save(self):
        config._write("history.json", self.items)


# ── 2.0: bookmarks, statistics and ratings ──────────────────
def _track_dict(tr: Track) -> dict:
    d = tr.to_dict()
    for k in ("tagged", "length"):
        d.pop(k, None)
    d["length"] = tr.length
    return d


class Bookmarks:
    """Places in tracks (bookmarks.json): [{"key", "pos", "added", ...the track}] in the order they were set."""

    def __init__(self):
        raw = config._read("bookmarks.json")
        self.items: list[dict] = [d for d in (raw if isinstance(raw, list) else [])
                                  if isinstance(d, dict) and d.get("path") and isinstance(d.get("pos"), (int, float))]

    def add(self, tr: Track, pos: float) -> dict:
        d = _track_dict(tr)
        d.update(key=key(tr), pos=round(max(0.0, float(pos)), 1), added=int(time.time()))
        k = d["key"]
        # one bookmark per place: a second one within a second replaces the first
        self.items = [x for x in self.items if not (x.get("key") == k and abs(float(x["pos"]) - d["pos"]) < 1.0)]
        self.items.append(d)
        self.save()
        return d

    def for_track(self, tr: Track | None) -> list[dict]:
        if tr is None:
            return []
        k = key(tr)
        return sorted((x for x in self.items if x.get("key") == k), key=lambda x: float(x["pos"]))

    def remove(self, item: dict):
        self.items = [x for x in self.items if x is not item]
        self.save()

    def clear_track(self, tr: Track) -> int:
        k = key(tr)
        n = len(self.items)
        self.items = [x for x in self.items if x.get("key") != k]
        self.save()
        return n - len(self.items)

    def all(self) -> list[dict]:
        """Newest first."""
        return sorted(self.items, key=lambda x: -int(x.get("added", 0)))

    @staticmethod
    def track_of(item: dict) -> Track:
        return Track.from_dict({k: v for k, v in item.items() if k not in ("key", "pos", "added")})

    def save(self):
        config._write("bookmarks.json", self.items)


def day(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts if ts is not None else time.time()))


class Stats:
    """stats.json: {"tracks": {key: {...track, plays, secs, last, rating}}, "days": {"YYYY-MM-DD": seconds}}.
    A play counts once the track was listened to for 30 s or half of it (the shorter); seconds are what was
    really heard (seeking does not count). Radio adds to the listening time, not to the tracks."""
    PLAYED_SECS = 30.0

    def __init__(self):
        raw = config._read("stats.json")
        raw = raw if isinstance(raw, dict) else {}
        self.tracks: dict[str, dict] = {k: v for k, v in (raw.get("tracks") or {}).items() if isinstance(v, dict)}
        self.days: dict[str, float] = {k: float(v) for k, v in (raw.get("days") or {}).items()
                                       if isinstance(v, (int, float))}
        self.dirty = False
        self._session: tuple[str, float, bool] | None = None      # (key, heard, counted) of the current play

    def _entry(self, tr: Track) -> dict:
        k = key(tr)
        e = self.tracks.get(k)
        if e is None:
            e = _track_dict(tr)
            e.update(plays=0, secs=0.0, last=0, rating=0)
            self.tracks[k] = e
        else:                                          # tags may have been read since
            for f in ("title", "artist", "album", "albumartist", "year", "genre"):
                if getattr(tr, f, ""):
                    e[f] = getattr(tr, f)
            if tr.length:
                e["length"] = tr.length
        return e

    def start(self, tr: Track | None):
        """A new play of tr begins (another track, or the same one again)."""
        self._session = (key(tr), 0.0, False) if tr is not None else None

    def listen(self, tr: Track, secs: float, now: float | None = None) -> bool:
        """secs more of tr were heard; True when this made it count as a play."""
        if secs <= 0 or secs > 5:
            return False
        today = day(now)
        self.days[today] = self.days.get(today, 0.0) + secs
        self.dirty = True
        if tr.is_stream:
            return False
        k = key(tr)
        if self._session is None or self._session[0] != k:
            self._session = (k, 0.0, False)
        _, heard, counted = self._session
        heard += secs
        e = self._entry(tr)
        e["secs"] = round(float(e.get("secs", 0)) + secs, 1)
        dur = tr.duration()
        need = min(self.PLAYED_SECS, dur / 2) if dur else self.PLAYED_SECS
        newly = False
        if not counted and heard >= need:
            e["plays"] = int(e.get("plays", 0)) + 1
            e["last"] = int(now if now is not None else time.time())
            counted = newly = True
        self._session = (k, heard, counted)
        return newly

    def rating(self, tr: Track) -> int:
        e = self.tracks.get(key(tr))
        return int(e.get("rating", 0)) if e else 0

    def set_rating(self, tr: Track, n: int):
        n = max(0, min(5, int(n)))
        if n == 0 and key(tr) not in self.tracks:
            return
        self._entry(tr)["rating"] = n
        self.dirty = True

    def plays(self, tr: Track) -> int:
        e = self.tracks.get(key(tr))
        return int(e.get("plays", 0)) if e else 0

    # ── queries
    def listened(self, days: int | None, now: float | None = None) -> float:
        """Seconds heard in the last `days` days, today included (None = all time)."""
        if days is None:
            return sum(self.days.values())
        now = now if now is not None else time.time()
        keep = {day(now - 86400 * i) for i in range(days)}
        return sum(v for k, v in self.days.items() if k in keep)

    def _track(self, e: dict) -> Track:
        return Track.from_dict({k: v for k, v in e.items() if k not in ("plays", "secs", "last", "rating")})

    def top_tracks(self, n: int = 100) -> list[tuple[Track, int, float]]:
        es = sorted((e for e in self.tracks.values() if int(e.get("plays", 0)) > 0),
                    key=lambda e: (-int(e.get("plays", 0)), -float(e.get("secs", 0))))
        return [(self._track(e), int(e.get("plays", 0)), float(e.get("secs", 0))) for e in es[:n]]

    def top_artists(self, n: int = 10) -> list[tuple[str, int, float]]:
        acc: dict[str, list] = {}
        for e in self.tracks.values():
            who = (e.get("artist") or e.get("albumartist") or "").strip()
            if not who or not int(e.get("plays", 0)):
                continue
            a = acc.setdefault(who.lower(), [who, 0, 0.0])
            a[1] += int(e.get("plays", 0))
            a[2] += float(e.get("secs", 0))
        return [tuple(v) for v in sorted(acc.values(), key=lambda v: (-v[1], -v[2]))[:n]]

    def rated(self, at_least: int = 4) -> list[Track]:
        es = sorted((e for e in self.tracks.values() if int(e.get("rating", 0)) >= at_least),
                    key=lambda e: (-int(e.get("rating", 0)), -int(e.get("plays", 0))))
        return [self._track(e) for e in es]

    def forgotten(self, days: int = 30, now: float | None = None) -> list[Track]:
        """Played before, but not for `days` days — the most played first."""
        edge = (now if now is not None else time.time()) - 86400 * days
        es = sorted((e for e in self.tracks.values() if int(e.get("plays", 0)) > 0 and int(e.get("last", 0)) < edge),
                    key=lambda e: (-int(e.get("plays", 0)), int(e.get("last", 0))))
        return [self._track(e) for e in es]

    def total_plays(self) -> int:
        return sum(int(e.get("plays", 0)) for e in self.tracks.values())

    def save(self, force: bool = False):
        if not (self.dirty or force):
            return
        config._write("stats.json", {"tracks": self.tracks, "days": self.days})
        self.dirty = False
