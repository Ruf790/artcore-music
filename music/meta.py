"""Tags (artist, album, title, year, track number), stream info (bits, rate, channels, length) and cover art.
mutagen reads all of it; covers also come from cover.jpg / folder.jpg / front.jpg next to the file."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import COVER_NAMES

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif")


@dataclass
class Tags:
    title: str = ""
    artist: str = ""
    album: str = ""
    albumartist: str = ""
    year: str = ""
    track: str = ""
    disc: str = ""
    genre: str = ""
    composer: str = ""
    comment: str = ""
    length: float = 0.0
    bits: int = 0
    rate: int = 0
    channels: int = 0
    bitrate: int = 0             # kbps
    cuesheet: str = ""           # embedded CUESHEET (FLAC / APE / WavPack)
    has_picture: bool = False
    extra: dict = field(default_factory=dict)


def _first(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        v = v[0] if v else ""
    if hasattr(v, "text"):                       # ID3 frames
        t = v.text
        v = t[0] if isinstance(t, list) and t else t
    if isinstance(v, tuple):                     # MP4 trkn (n, total)
        v = v[0]
    return str(v).strip()


def _num(s: str) -> str:
    """'03/12' → '3'."""
    m = re.match(r"\s*(\d+)", s or "")
    return str(int(m.group(1))) if m else ""


def _year(s: str) -> str:
    m = re.search(r"(\d{4})", s or "")
    return m.group(1) if m else ""


ID3_MAP = {"title": "TIT2", "artist": "TPE1", "album": "TALB", "albumartist": "TPE2", "year": "TDRC",
           "track": "TRCK", "disc": "TPOS", "genre": "TCON", "composer": "TCOM"}
MP4_MAP = {"title": "\xa9nam", "artist": "\xa9ART", "album": "\xa9alb", "albumartist": "aART", "year": "\xa9day",
           "track": "trkn", "disc": "disk", "genre": "\xa9gen", "composer": "\xa9wrt", "comment": "\xa9cmt"}
VORBIS_MAP = {"title": "title", "artist": "artist", "album": "album", "albumartist": "albumartist", "year": "date",
              "track": "tracknumber", "disc": "discnumber", "genre": "genre", "composer": "composer",
              "comment": "comment"}
ASF_MAP = {"title": "Title", "artist": "Author", "album": "WM/AlbumTitle", "albumartist": "WM/AlbumArtist",
           "year": "WM/Year", "track": "WM/TrackNumber", "disc": "WM/PartOfSet", "genre": "WM/Genre",
           "composer": "WM/Composer", "comment": "Description"}
APE_MAP = {"title": "Title", "artist": "Artist", "album": "Album", "albumartist": "Album Artist", "year": "Year",
           "track": "Track", "disc": "Disc", "genre": "Genre", "composer": "Composer", "comment": "Comment"}


def read(path: str) -> Tags:
    tg = Tags()
    try:
        import mutagen
        f = mutagen.File(path)
    except Exception:
        f = None
    if f is None:
        return tg
    info = getattr(f, "info", None)
    if info is not None:
        tg.length = float(getattr(info, "length", 0) or 0)
        tg.rate = int(getattr(info, "sample_rate", 0) or 0)
        tg.channels = int(getattr(info, "channels", 0) or 0)
        tg.bits = int(getattr(info, "bits_per_sample", 0) or getattr(info, "bits_per_raw_sample", 0) or 0)
        br = int(getattr(info, "bitrate", 0) or 0)
        tg.bitrate = br // 1000 if br > 10000 else br
    tags = f.tags
    if tags is None:
        return tg
    keys = set()
    try:
        keys = set(tags.keys())
    except Exception:
        pass
    cls = type(tags).__name__
    if cls == "ID3" or any(k[:4] in ("TIT2", "TPE1", "TALB", "APIC") for k in keys):
        for attr, frame in ID3_MAP.items():
            setattr(tg, attr, _first(tags.get(frame)))
        tg.comment = next((_first(fr) for fr in tags.getall("COMM") if not fr.desc), "") \
            if hasattr(tags, "getall") else ""
        tg.has_picture = any(k.startswith("APIC") for k in keys)
    elif cls == "MP4Tags":
        for attr, k in MP4_MAP.items():
            setattr(tg, attr, _first(tags.get(k)))
        tg.has_picture = "covr" in keys
    elif cls == "APEv2":
        low = {k.lower(): k for k in keys}
        for attr, k in APE_MAP.items():
            real = low.get(k.lower())
            setattr(tg, attr, _first(tags.get(real)) if real else "")
        tg.cuesheet = _first(tags.get(low["cuesheet"])) if "cuesheet" in low else ""
        tg.has_picture = "cover art (front)" in low
    elif cls == "ASFTags":                       # WMA
        for attr, k in ASF_MAP.items():
            setattr(tg, attr, _first(tags.get(k)))
        tg.has_picture = "WM/Picture" in keys
    else:                                        # Vorbis comments: FLAC, Ogg, Opus
        get = lambda k: _first(tags.get(k) or tags.get(k.upper()))
        for attr, k in VORBIS_MAP.items():
            setattr(tg, attr, get(k))
        if not tg.year:
            tg.year = get("year")
        if not tg.albumartist:
            tg.albumartist = get("album artist")
        tg.cuesheet = get("cuesheet")
        tg.has_picture = bool(getattr(f, "pictures", None)) or "metadata_block_picture" in {k.lower() for k in keys}
    tg.track = _num(tg.track)
    tg.disc = _num(tg.disc)
    tg.year = _year(tg.year)
    return tg


def embedded_picture(path: str) -> bytes:
    """The front cover (or the first picture) stored in the file's tags."""
    try:
        import mutagen
        f = mutagen.File(path)
    except Exception:
        return b""
    if f is None:
        return b""
    pics = []
    try:
        for p in getattr(f, "pictures", None) or []:          # FLAC
            pics.append((getattr(p, "type", 0), p.data))
        tags = f.tags
        if tags is not None:
            keys = list(tags.keys())
            for k in keys:
                if str(k).startswith("APIC"):                    # ID3
                    fr = tags[k]
                    pics.append((getattr(fr, "type", 0), fr.data))
            if "covr" in keys:                                   # MP4
                for c in tags["covr"]:
                    pics.append((3, bytes(c)))
            for k in keys:
                lk = str(k).lower()
                if lk == "metadata_block_picture":               # Ogg / Opus
                    import base64
                    from mutagen.flac import Picture
                    for b64 in tags[k]:
                        try:
                            pic = Picture(base64.b64decode(b64))
                            pics.append((pic.type, pic.data))
                        except Exception:
                            pass
                elif lk == "wm/picture":                         # WMA: type, size, mime\0, description\0, data
                    for x in tags[k]:
                        raw = bytes(x.value)
                        n = int.from_bytes(raw[1:5], "little")
                        if 0 < n <= len(raw):
                            pics.append((raw[0], raw[-n:]))
                elif lk.startswith("cover art"):                 # APEv2: "name\0data"
                    raw = bytes(tags[k].value)
                    pics.append((3 if "front" in lk else 0, raw.split(b"\x00", 1)[-1]))
    except Exception:
        pass
    if not pics:
        return b""
    pics.sort(key=lambda p: 0 if p[0] == 3 else 1)                # 3 = front cover
    return pics[0][1]


def folder_cover(path: str) -> str:
    """cover.jpg / folder.jpg / front.png … next to the file (also one level up for CD1/CD2 folders)."""
    d = os.path.dirname(path)
    for folder in (d, os.path.dirname(d)):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        imgs = [n for n in names if n.lower().endswith(IMAGE_EXT)]
        for want in COVER_NAMES:
            for n in imgs:
                if os.path.splitext(n)[0].lower() == want:
                    return os.path.join(folder, n)
        if folder == d:
            for n in imgs:                               # «Artist - Album (front).jpg», «AlbumArt_{…}_Large.jpg»
                low = n.lower()
                if "front" in low or "cover" in low or "albumart" in low and "large" in low:
                    return os.path.join(folder, n)
            if len(imgs) == 1:
                return os.path.join(folder, imgs[0])
    return ""


def cover_bytes(path: str) -> bytes:
    data = embedded_picture(path)
    if data:
        return data
    p = folder_cover(path)
    if p:
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError:
            pass
    return b""


# ── writing ──────────────────────────────────────────────────
EDITABLE = ("title", "artist", "album", "albumartist", "year", "track", "genre", "disc", "composer", "comment", "lyrics")


def write(path: str, values: dict) -> None:
    """Write tags: {"title": "…", "artist": "…", …} (keys of EDITABLE); "" removes the tag. Raises on failure.
    MP3 / WAV / AIFF / DSF get ID3v2.3 (read by every player and by Windows), FLAC / Ogg / Opus Vorbis comments,
    M4A MP4 atoms, APE / WavPack / TAK / MPC APEv2, WMA ASF."""
    import mutagen
    f = mutagen.File(path)
    if f is None:
        raise ValueError("unsupported file")
    if f.tags is None:
        f.add_tags()
    tags = f.tags
    cls = type(tags).__name__
    vals = {k: (str(v) if v is not None else "").strip() for k, v in values.items() if k in EDITABLE}
    from mutagen.id3 import ID3
    if isinstance(tags, ID3):                                # MP3, and the ID3 chunk of WAV / AIFF / DSF
        from mutagen import id3
        for attr, v in vals.items():
            if attr == "comment":                            # the plain one; iTunes' own (iTunNORM…) stay
                for k in [k for k, fr in tags.items() if k.startswith("COMM") and not fr.desc]:
                    del tags[k]
                if v:
                    tags.add(id3.COMM(encoding=3, lang="eng", desc="", text=[v]))
                continue
            if attr == "lyrics":
                tags.delall("USLT")
                if v:
                    tags.add(id3.USLT(encoding=3, lang="eng", desc="", text=v))
                continue
            fid = ID3_MAP[attr]
            tags.delall(fid)
            if fid == "TDRC":
                tags.delall("TYER")
            if v:
                tags.add(getattr(id3, fid)(encoding=3, text=[v]))
        try:
            f.save(v2_version=3)
        except TypeError:
            f.save()
        return
    if cls == "MP4Tags":
        for attr, v in vals.items():
            k = "\xa9lyr" if attr == "lyrics" else MP4_MAP[attr]
            if attr in ("track", "disc"):
                old = tags.get(k) or [(0, 0)]
                n = int(_num(v) or 0)
                if n:
                    tags[k] = [(n, old[0][1] if old and len(old[0]) > 1 else 0)]
                else:
                    tags.pop(k, None)
            elif v:
                tags[k] = [v]
            else:
                tags.pop(k, None)
    elif cls == "APEv2":
        low = {k.lower(): k for k in tags.keys()}
        for attr, v in vals.items():
            k = "Lyrics" if attr == "lyrics" else APE_MAP[attr]
            for x in (k.lower(), "unsyncedlyrics" if attr == "lyrics" else ""):
                if x in low:
                    del tags[low[x]]
            if v:
                tags[k] = v
    elif cls == "ASFTags":
        for attr, v in vals.items():
            k = "WM/Lyrics" if attr == "lyrics" else ASF_MAP[attr]
            if k in tags:
                del tags[k]
            if v:
                tags[k] = [v]
    else:                                                    # Vorbis comments
        for attr, v in vals.items():
            k = "lyrics" if attr == "lyrics" else VORBIS_MAP[attr]
            also = {"year": "year", "albumartist": "album artist", "lyrics": "unsyncedlyrics"}.get(attr, k)
            for old in {x.lower() for x in tags.keys()} & {k, also}:
                del tags[old]
            if v:
                tags[k] = [v]
    f.save()


def image_mime(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return ""


def write_picture(path: str, data: bytes) -> None:
    """Store a JPEG / PNG as the front cover in the file's tags, in place of the pictures that count as its cover;
    b"" removes them. Raises on failure."""
    import base64

    import mutagen
    from mutagen.flac import FLAC, Picture
    from mutagen.id3 import APIC, ID3
    mime = image_mime(data)
    if data and not mime:
        raise ValueError("JPEG or PNG expected")
    f = mutagen.File(path)
    if f is None:
        raise ValueError("unsupported file")
    if f.tags is None:
        f.add_tags()
    tags = f.tags
    cls = type(tags).__name__

    def picture() -> Picture:
        pic = Picture()
        pic.type, pic.mime, pic.data = 3, mime, data
        return pic

    if isinstance(tags, ID3):
        tags.delall("APIC")
        if data:
            tags.add(APIC(encoding=3, mime=mime, type=3, desc="", data=data))
        try:
            f.save(v2_version=3)
        except TypeError:
            f.save()
        return
    if isinstance(f, FLAC):
        f.clear_pictures()
        if data:
            f.add_picture(picture())
    elif cls == "MP4Tags":
        from mutagen.mp4 import MP4Cover
        if data:
            tags["covr"] = [MP4Cover(data, MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG)]
        else:
            tags.pop("covr", None)
    elif cls == "APEv2":
        from mutagen.apev2 import BINARY, APEValue
        for k in [k for k in tags.keys() if k.lower().startswith("cover art")]:
            del tags[k]
        if data:
            name = b"cover.png" if mime == "image/png" else b"cover.jpg"
            tags["Cover Art (Front)"] = APEValue(name + b"\x00" + data, BINARY)
    elif cls == "ASFTags":
        import struct
        from mutagen.asf import ASFByteArrayAttribute
        if "WM/Picture" in tags:
            del tags["WM/Picture"]
        if data:                                             # type, size, mime, description, data
            raw = struct.pack("<BI", 3, len(data)) + (mime + "\0").encode("utf-16-le") + b"\0\0" + data
            tags["WM/Picture"] = [ASFByteArrayAttribute(raw)]
    else:                                                    # Ogg / Opus
        for k in {x.lower() for x in tags.keys()} & {"metadata_block_picture", "coverart", "coverartmime"}:
            del tags[k]
        if data:
            tags["metadata_block_picture"] = [base64.b64encode(picture().write()).decode("ascii")]
    f.save()


# ── everything about a file (the «File information» window) ──
@dataclass
class Info:
    tags: Tags = field(default_factory=Tags)
    kind: str = ""               # the tag format: ID3v2.3, Vorbis, APEv2, MP4, ASF ("" = none)
    codec: str = ""
    size: int = 0
    mtime: float = 0.0
    vbr: str = ""                # CBR / VBR / ABR where the file says so
    encoder: str = ""
    gain_track: str = ""
    gain_album: str = ""
    writable: bool = False
    raw: list = field(default_factory=list)      # [(name, value)] every tag as it is stored
    cuesheet: str = ""


def _shown(v) -> str:
    """A stored value as text; pictures and other binary data as their size."""
    if isinstance(v, (list, tuple)):
        return "; ".join(_shown(x) for x in v)
    if type(v).__name__ == "APIC":
        return f"<{v.mime}, {len(v.data)} B>"
    if hasattr(v, "text") and not isinstance(v, str):
        tx = v.text
        return "; ".join(str(x) for x in tx) if isinstance(tx, list) else str(tx)
    raw = getattr(v, "value", v)
    if isinstance(raw, (bytes, bytearray)):
        return f"<{len(raw)} B>"
    return str(raw)


def inspect(path: str) -> Info:
    out = Info(codec=os.path.splitext(path)[1].lstrip(".").upper())
    try:
        st = os.stat(path)
        out.size, out.mtime = st.st_size, st.st_mtime
    except OSError:
        return out
    out.tags = read(path)
    out.cuesheet = out.tags.cuesheet
    try:
        import mutagen
        f = mutagen.File(path)
    except Exception:
        f = None
    if f is None:
        return out
    info = f.info
    codec = str(getattr(info, "codec", "") or "").lower()
    if codec.startswith("alac"):
        out.codec = "ALAC"
    elif codec.startswith("mp4a"):
        out.codec = "AAC"
    mode = getattr(info, "bitrate_mode", None)
    out.vbr = {1: "CBR", 2: "VBR", 3: "ABR"}.get(int(mode), "") if mode is not None else ""
    out.encoder = str(getattr(info, "encoder_info", "") or "")
    if out.tags.bitrate == 0 and out.tags.length and out.size:
        out.tags.bitrate = round(out.size * 8 / out.tags.length / 1000)
    tags = f.tags
    if tags is None:
        try:
            f.add_tags()                              # in memory only: can this format hold tags at all?
            out.writable = os.access(path, os.W_OK)
        except Exception:
            pass
        return out
    out.writable = os.access(path, os.W_OK)
    cls = type(tags).__name__
    from mutagen.id3 import ID3
    if isinstance(tags, ID3):
        out.kind = "ID3v" + ".".join(str(x) for x in tags.version[:2])
    else:
        out.kind = {"MP4Tags": "MP4", "APEv2": "APEv2", "ASFTags": "ASF"}.get(cls, "Vorbis")
        if out.kind == "Vorbis" and not out.encoder:
            out.encoder = str(getattr(tags, "vendor", "") or "")
    try:
        if out.kind == "Vorbis":
            items = [(k.upper(), v) for k, v in tags]         # repeated names (two artists) stay apart
        else:
            items = [(str(k), v) for k, v in tags.items()]
    except Exception:
        items = []
    for k, v in items:
        low = k.lower()
        text = f"<{len(v) * 3 // 4} B>" if low == "metadata_block_picture" else _shown(v)
        out.raw.append((k, text))
        if "replaygain_track_gain" in low:
            out.gain_track = _gain(v)
        elif "replaygain_album_gain" in low:
            out.gain_album = _gain(v)
        elif not out.encoder and low in ("tsse", "tenc", "encoder", "\xa9too", "wm/encodingsettings"):
            out.encoder = text
    for pic in getattr(f, "pictures", None) or []:
        out.raw.append(("PICTURE", f"<{pic.mime}, {len(pic.data)} B>"))
    out.raw.sort(key=lambda x: x[0].lower())
    return out


def _gain(v) -> str:
    v = v[0] if isinstance(v, list) and v else v
    if isinstance(v, bytes):                             # MP4 freeform atoms
        return bytes(v).decode("utf-8", "replace").strip()
    return _shown(v).strip()


FILENAME_PATTERNS = {
    "artist_title":       r"^(?P<artist>.+?)\s+[-–—]\s+(?P<title>.+)$",
    "track_artist_title": r"^(?P<track>\d{1,3})[\s.\-_)]*\s*(?P<artist>.+?)\s+[-–—]\s+(?P<title>.+)$",
    "track_title":        r"^(?P<track>\d{1,3})[\s.\-_)]+\s*(?P<title>.+)$",
    "artist_album_track_title": r"^(?P<artist>.+?)\s+[-–—]\s+(?P<album>.+?)\s+[-–—]\s+(?P<track>\d{1,3})\s+[-–—]\s+"
                                r"(?P<title>.+)$",
    "title":              r"^(?P<title>.+)$",
}


def from_filename(path: str, pattern: str) -> dict:
    """Tags guessed from «05 - DJ X - Track Y.mp3» by a FILENAME_PATTERNS key ({} if it does not fit)."""
    stem = os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip()
    m = re.match(FILENAME_PATTERNS[pattern], stem)
    if not m:
        return {}
    out = {k: re.sub(r"\s+", " ", v).strip() for k, v in m.groupdict().items() if v}
    if "track" in out:
        out["track"] = _num(out["track"])
    return out
