"""Recording an internet radio: its own connection to the station, the bytes saved as they are sent
(MP3 / AAC / Ogg — no re-encoding), the ICY metadata taken out of the stream. One file, or a file per track by
the titles the station sends. Files go to <Music>\\ArtCore Radio\\<station>.

Python's http.client refuses SHOUTcast's "ICY 200 OK", so the request is made over a plain socket (HTTP/1.0:
no chunked replies); redirects and a .pls / .m3u behind the link are followed."""
from __future__ import annotations

import os
import re
import socket
import ssl
import threading
import time
from urllib.parse import urljoin, urlsplit

from PySide6.QtCore import QObject, Signal

from . import APP_TITLE


# ── pure helpers (tested) ────────────────────────────────────
def parse_icy_title(meta: str) -> str | None:
    """StreamTitle='…'; → the title ('' = the station sends an empty one), None = no StreamTitle at all."""
    i = meta.find("StreamTitle='")
    if i < 0:
        return None
    rest = meta[i + len("StreamTitle='"):]
    j = rest.find("';")
    if j < 0:
        j = rest.rfind("'")
    return (rest[:j] if j >= 0 else rest).strip("\0 ").strip()


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1251", errors="replace")


class IcySplitter:
    """Feed the raw stream in pieces of any size: audio goes to on_audio(bytes), every changed title to
    on_title(str). metaint 0 = the station sends no metadata: all of it is audio."""

    def __init__(self, metaint: int, on_audio, on_title):
        self.metaint = max(0, int(metaint or 0))
        self.on_audio = on_audio
        self.on_title = on_title
        self.left = self.metaint           # audio bytes until the next metadata block
        self.meta_len = -1                 # >= 0: reading a metadata block of this size
        self.meta = bytearray()
        self.last: str | None = None

    def feed(self, data: bytes):
        if not self.metaint:
            if data:
                self.on_audio(bytes(data))
            return
        i, n = 0, len(data)
        while i < n:
            if self.meta_len < 0 and self.left > 0:
                k = min(self.left, n - i)
                self.on_audio(bytes(data[i:i + k]))
                self.left -= k
                i += k
            elif self.meta_len < 0:                       # the length byte
                self.meta_len = data[i] * 16
                i += 1
                self.meta.clear()
                if self.meta_len == 0:
                    self.meta_len = -1
                    self.left = self.metaint
            else:
                k = min(self.meta_len - len(self.meta), n - i)
                self.meta += data[i:i + k]
                i += k
                if len(self.meta) >= self.meta_len:
                    title = parse_icy_title(_decode(bytes(self.meta)))
                    self.meta_len = -1
                    self.left = self.metaint
                    if title is not None and title != self.last:
                        self.last = title
                        if title:
                            self.on_title(title)


_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_name(s: str, limit: int = 120) -> str:
    """A file / folder name Windows accepts."""
    s = _BAD.sub("_", s or "").strip().strip(".").strip()
    s = re.sub(r"\s+", " ", s)
    if s.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                   *(f"LPT{i}" for i in range(1, 10))}:
        s = "_" + s
    return s[:limit].rstrip(" .") or "radio"


def ext_for(content_type: str | None) -> str:
    ct = (content_type or "").lower()
    if "aac" in ct or "mp4" in ct:
        return "aac"
    if "opus" in ct:
        return "opus"
    if "ogg" in ct:
        return "ogg"
    if "flac" in ct:
        return "flac"
    return "mp3"


def music_dir() -> str:
    """The user's Music folder (where Windows has it, also when moved to another drive)."""
    if os.name == "nt":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes
            # FOLDERID_Music {4BD8D571-6D19-48D3-BE97-422220080E43}
            g = uuid.UUID("4BD8D571-6D19-48D3-BE97-422220080E43").bytes_le
            buf = ctypes.c_wchar_p()
            fn = ctypes.windll.shell32.SHGetKnownFolderPath
            fn.argtypes = [ctypes.c_char_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
            if fn(g, 0, None, ctypes.byref(buf)) == 0 and buf.value:
                path = buf.value
                ctypes.windll.ole32.CoTaskMemFree(buf)
                return path
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Music")


def unique_path(folder: str, name: str, ext: str) -> str:
    p = os.path.join(folder, f"{name}.{ext}")
    n = 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{name} ({n}).{ext}")
        n += 1
    return p


# ── the connection ───────────────────────────────────────────
class RecordError(Exception):
    pass


def open_stream(url: str, timeout: float = 15.0, hops: int = 6):
    """→ (socket, headers {lower name: value}, the first body bytes). Follows redirects and playlists."""
    for _ in range(hops):
        u = urlsplit(url)
        if u.scheme not in ("http", "https", "icy"):
            raise RecordError(f"{u.scheme}: not supported")
        host = u.hostname or ""
        port = u.port or (443 if u.scheme == "https" else 80)
        sock = socket.create_connection((host, port), timeout=timeout)
        try:
            if u.scheme == "https":
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            path = (u.path or "/") + ("?" + u.query if u.query else "")
            hostport = host if u.port is None else f"{host}:{u.port}"
            req = (f"GET {path} HTTP/1.0\r\nHost: {hostport}\r\nUser-Agent: {APP_TITLE}\r\n"
                   f"Icy-MetaData: 1\r\nAccept: */*\r\nConnection: close\r\n\r\n")
            sock.sendall(req.encode("latin1", errors="replace"))
            raw = b""
            while b"\r\n\r\n" not in raw and b"\n\n" not in raw:
                chunk = sock.recv(4096)
                if not chunk:
                    raise RecordError("the station closed the connection")
                raw += chunk
                if len(raw) > 65536:
                    raise RecordError("bad reply")
            sep = b"\r\n\r\n" if b"\r\n\r\n" in raw else b"\n\n"
            head, body = raw.split(sep, 1)
            lines = head.decode("latin1").splitlines()
            m = re.match(r"^(?:HTTP/\d(?:\.\d)?|ICY)\s+(\d{3})", lines[0] if lines else "", re.I)
            if not m:
                raise RecordError("bad reply")
            code = int(m.group(1))
            hdr = {}
            for ln in lines[1:]:
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    hdr[k.strip().lower()] = v.strip()
            if code in (301, 302, 303, 307, 308) and hdr.get("location"):
                sock.close()
                url = urljoin(url, hdr["location"])
                continue
            if code != 200:
                raise RecordError(f"HTTP {code}")
            ct = hdr.get("content-type", "").lower()
            low = u.path.lower()
            if any(x in ct for x in ("scpls", "mpegurl", "x-pls", "text/")) or low.endswith((".pls", ".m3u", ".m3u8")):
                while len(body) < 65536:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    body += chunk
                sock.close()
                text = _decode(body)
                if "#EXT-X-" in text:
                    raise RecordError("HLS streams can not be recorded")
                links = re.findall(r"(?im)^(?:File\d+\s*=\s*)?\s*((?:https?|icy)://\S+)", text)
                if not links:
                    raise RecordError("no stream in the playlist")
                url = links[0]
                continue
            return sock, hdr, body
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise
    raise RecordError("too many redirects")


class Recorder(QObject):
    """One recording at a time. Counters are read by the window (a timer); finished comes once at the end."""
    finished = Signal(int, str, str)          # files written, folder, error ("" = fine)
    title = Signal(str)                       # the file being written now (its name)

    def __init__(self, base: str | None = None):
        super().__init__()
        self.base = base                      # tests: where to write instead of the Music folder
        self.url = ""
        self.station = ""
        self.per_track = False
        self.bytes = 0
        self.files = 0
        self.file = ""
        self.folder = ""
        self.started = 0.0
        self._stop = threading.Event()
        self._sock = None
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, url: str, station: str, per_track: bool):
        self.stop()
        self.url, self.station, self.per_track = url, station or "radio", per_track
        self.bytes = self.files = 0
        self.file = ""
        self.folder = os.path.join(self.base or os.path.join(music_dir(), "ArtCore Radio"), safe_name(self.station))
        self.started = time.monotonic()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True, name="radio-rec")
        self._thread.start()

    def stop(self, wait: float = 3.0):
        t = self._thread
        if t is None:
            return
        self._stop.set()
        s = self._sock
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        t.join(wait)
        self._thread = None

    def _run(self, stop: threading.Event):
        err = ""
        out = {"f": None, "path": "", "n": 0, "name": ""}
        written: list[str] = []

        def close():
            f = out["f"]
            if f is None:
                return
            f.close()
            out["f"] = None
            if out["n"] == 0:
                try:
                    os.remove(out["path"])
                except OSError:
                    pass
            else:
                written.append(out["path"])
                self.files = len(written)

        try:
            sock, hdr, first = open_stream(self.url)
            self._sock = sock
            if stop.is_set():
                sock.close()
                return
            sock.settimeout(20)
            ext = ext_for(hdr.get("content-type"))
            os.makedirs(self.folder, exist_ok=True)
            out["name"] = f"{safe_name(self.station, 80)} {time.strftime('%Y-%m-%d %H-%M')}"

            def audio(b: bytes):
                if out["f"] is None:
                    out["path"] = unique_path(self.folder, out["name"], ext)
                    out["f"] = open(out["path"], "wb")
                    out["n"] = 0
                    self.file = os.path.basename(out["path"])
                    self.title.emit(self.file)
                out["f"].write(b)
                out["n"] += len(b)
                self.bytes += len(b)

            def title(s: str):
                if self.per_track:
                    close()
                    out["name"] = safe_name(s)

            sp = IcySplitter(int(hdr.get("icy-metaint", "0") or 0), audio, title)
            sp.feed(first)
            while not stop.is_set():
                try:
                    b = sock.recv(16384)
                except socket.timeout:
                    err = "timeout"
                    break
                if not b:
                    if not stop.is_set():
                        err = "the station closed the connection"
                    break
                sp.feed(b)
        except OSError as e:
            if not stop.is_set():
                err = str(e) or e.__class__.__name__
        except RecordError as e:
            err = str(e)
        finally:
            try:
                close()
            except OSError as e:
                err = err or str(e)
            s, self._sock = self._sock, None
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
            self.files = len(written)
            self.finished.emit(len(written), self.folder, err)
