"""«File information» (F4): the tags to read and edit in place, what the file is, its cover, lyrics, CUE sheet and
every tag as it is stored; ◀ ▶ go through the playlist."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QFontDatabase, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import APP_TITLE, cue, lyrics, meta, style, winint
from .i18n import t
from .playlist import Track
from .widgets import CoverView, ElideLabel, StarsView, ctl_button, fmt_time

IMAGES = "*.jpg *.jpeg *.png *.webp *.bmp *.gif"


def human_size(n: int) -> str:
    if n >= 1 << 30:
        return f"{n / (1 << 30):.2f} {t('unit_gb')}"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.2f} {t('unit_mb')}"
    return f"{n / 1024:.1f} {t('unit_kb')}"


def quality(tg: meta.Tags, vbr: str = "") -> str:
    """«44100 Hz · 1049 kbps · 16 bit · Stereo»."""
    ch = {1: t("fi_ch_mono"), 2: t("fi_ch_stereo"), 6: "5.1", 8: "7.1"}.get(tg.channels, t("fi_ch_n", tg.channels))
    bits = [f"{tg.rate} {t('unit_hz')}" if tg.rate else "",
            f"{tg.bitrate} {t('unit_kbps')}" + (f" {vbr}" if vbr else "") if tg.bitrate else "",
            f"{tg.bits} {t('unit_bit')}" if tg.bits else "", ch if tg.channels else ""]
    return " · ".join(b for b in bits if b)


def as_cover(data: bytes) -> bytes:
    """A picture tags can hold: JPEG and PNG as they are, the others turned into JPEG (b"" = not a picture)."""
    img = QImage.fromData(data)
    if img.isNull():
        return b""
    if meta.image_mime(data):
        return data
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.convertToFormat(QImage.Format_RGB32).save(buf, "JPEG", 93)
    return bytes(buf.data())


class FileInfoDialog(QDialog):
    FIELDS = ("title", "artist", "album", "albumartist", "genre", "composer", "year", "track", "disc", "comment")
    TECH = ("format", "length", "quality", "size", "modified", "gain", "encoder", "played")

    def __init__(self, win, track: Track):
        super().__init__(win)
        self.win = win
        self.tr = track
        self.setWindowTitle(t("file_info") + " — " + APP_TITLE)
        self.resize(860, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        # the file and what to do with it
        bar = QFrame()
        bar.setObjectName("pathBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 4, 6, 4)
        h.setSpacing(2)
        self.path = ElideLabel()
        self.path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        h.addWidget(self.path, 1)
        h.addWidget(ctl_button("fa6s.copy", t("fi_copy_path"), 14, self.copy_path))
        h.addWidget(ctl_button("fa6s.clipboard-list", t("fi_copy_info"), 14, self.copy_info))
        self.b_folder = ctl_button("fa6s.folder-open", t("show_in_folder"), 14, self.show_folder)
        h.addWidget(self.b_folder)
        self.b_prev = ctl_button("fa6s.chevron-left", t("fi_prev") + " (Alt+←)", 14, lambda: self.step(-1))
        self.b_next = ctl_button("fa6s.chevron-right", t("fi_next") + " (Alt+→)", 14, lambda: self.step(1))
        h.addWidget(self.b_prev)
        h.addWidget(self.b_next)
        lay.addWidget(bar)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._general(), t("fi_general"))
        self.tabs.addTab(self._lyrics(), t("fi_lyrics"))
        self.cue = QPlainTextEdit()
        self.cue.setReadOnly(True)
        self.cue.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.cue.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.tabs.addTab(self._padded(self.cue), "CUE")
        self.raw = QTreeWidget()
        self.raw.setObjectName("playlist")
        self.raw.setHeaderLabels([t("fi_tag"), t("fi_value")])
        self.raw.setRootIsDecorated(False)
        self.raw.setAlternatingRowColors(True)
        self.raw.setColumnWidth(0, 230)
        self.tabs.addTab(self._padded(self.raw), t("fi_all"))
        lay.addWidget(self.tabs, 1)

        foot = QHBoxLayout()
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)
        foot.addWidget(self.note, 1)
        self.b_save = QPushButton(style.icon("fa6s.floppy-disk", "#ffffff"), " " + t("fi_save"))
        self.b_save.setObjectName("primary")
        self.b_save.setAutoDefault(False)
        self.b_save.clicked.connect(self.save)
        foot.addWidget(self.b_save)
        b = QPushButton(t("fi_close"))
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        foot.addWidget(b)
        lay.addLayout(foot)
        for keys, fn in (("Ctrl+S", self.save), ("F4", self.reject), ("Alt+Left", lambda: self.step(-1)),
                         ("Alt+Right", lambda: self.step(1))):
            QShortcut(QKeySequence(keys), self, activated=fn)
        self.load(track)

    # ── building ──────────────────────────────────────────────
    @staticmethod
    def _padded(w: QWidget) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.addWidget(w)
        return page

    def _general(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(16, 14, 16, 12)
        row.setSpacing(22)
        left = QVBoxLayout()
        left.setSpacing(0)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        grid.setColumnStretch(1, 1)
        self.edits: dict[str, QLineEdit] = {}

        def name(key: str) -> QLabel:
            lab = QLabel(key)
            lab.setObjectName("fieldName")
            return lab
        r = 0
        def edit(f: str) -> QLineEdit:
            e = self.edits[f] = QLineEdit()
            e.setObjectName("flat")
            e.setPlaceholderText("—")
            e.textEdited.connect(self._sync)
            return e
        for f in self.FIELDS:
            if f in ("track", "disc"):                       # on the line of the year
                continue
            e = edit(f)
            grid.addWidget(name(t("tag_" + f)), r, 0)
            if f == "year":                                  # three short ones on a line
                three = QHBoxLayout()
                three.setSpacing(6)
                three.addWidget(e, 1)
                for k in ("track", "disc"):
                    three.addSpacing(6)
                    three.addWidget(name(t("fi_" + k)))
                    three.addWidget(edit(k), 1)
                grid.addLayout(three, r, 1)
            else:
                grid.addWidget(e, r, 1)
            r += 1
        left.addLayout(grid)
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        left.addSpacing(10)
        left.addWidget(line)
        left.addSpacing(10)
        grid2 = QGridLayout()
        grid.setColumnMinimumWidth(0, 142)
        grid2.setColumnMinimumWidth(0, 142)
        grid2.setHorizontalSpacing(19)
        grid2.setVerticalSpacing(5)
        grid2.setColumnStretch(1, 1)
        self.tech: dict[str, QLabel] = {}
        for i, k in enumerate(self.TECH):
            grid2.addWidget(name(t("fi_" + k)), i, 0, Qt.AlignTop)
            lab = ElideLabel() if k == "encoder" else QLabel()
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.tech[k] = lab
            if k == "played":                                # plays and the rating, set right here
                h = QHBoxLayout()
                h.setSpacing(10)
                self.stars = StarsView()
                self.stars.picked.connect(self._rate)
                h.addWidget(self.stars)
                h.addWidget(lab)
                h.addStretch(1)
                grid2.addLayout(h, i, 1)
            else:
                grid2.addWidget(lab, i, 1)
        left.addLayout(grid2)
        left.addStretch(1)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        self.cover = CoverView(radius=0.04)
        self.cover.setFixedSize(270, 270)
        self.cover.setCursor(Qt.ArrowCursor)
        right.addWidget(self.cover)
        self.cover_note = QLabel()
        self.cover_note.setObjectName("hint")
        self.cover_note.setAlignment(Qt.AlignCenter)
        self.cover_note.setWordWrap(True)
        self.cover_note.setFixedWidth(270)
        right.addWidget(self.cover_note)
        self.embed = QCheckBox(t("fi_embed"))
        self.embed.setToolTip(t("fi_embed_tip"))
        self.embed.clicked.connect(self._embed_clicked)
        right.addWidget(self.embed)
        h = QHBoxLayout()
        self.b_pick = QPushButton(t("fi_pick"))
        self.b_pick.setAutoDefault(False)
        self.b_pick.clicked.connect(self.pick_cover)
        self.b_export = QPushButton(t("fi_export"))
        self.b_export.setAutoDefault(False)
        self.b_export.clicked.connect(self.export_cover)
        h.addWidget(self.b_pick, 1)
        h.addWidget(self.b_export, 1)
        right.addLayout(h)
        right.addStretch(1)
        row.addLayout(right)
        return page

    def _lyrics(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        self.lyr = QPlainTextEdit()
        self.lyr.setPlaceholderText(t("fi_no_lyrics"))
        self.lyr.textChanged.connect(self._sync)
        lay.addWidget(self.lyr, 1)
        h = QHBoxLayout()
        self.lyr_note = QLabel()
        self.lyr_note.setObjectName("hint")
        self.lyr_note.setWordWrap(True)
        h.addWidget(self.lyr_note, 1)
        self.b_lyr = QPushButton(t("fi_lyr_file"))
        self.b_lyr.setAutoDefault(False)
        self.b_lyr.clicked.connect(self.lyrics_from_file)
        h.addWidget(self.b_lyr)
        lay.addLayout(h)
        return page

    # ── showing a track ───────────────────────────────────────
    def load(self, tr: Track):
        self.tr = tr
        self.info = info = meta.inspect(tr.path)
        tg = info.tags
        self._loading = True
        self.path.setText(tr.path)
        self.path.setToolTip(tr.path)
        if tr.is_cue:                                        # the names come from the sheet
            vals = {"title": tr.title, "artist": tr.artist, "album": tr.album, "albumartist": tr.albumartist,
                    "genre": tr.genre, "year": tr.year, "track": tr.number}
        else:
            vals = {f: getattr(tg, f) for f in self.FIELDS}
        self.can_write = info.writable and not tr.is_cue
        self.orig = {f: vals.get(f, "") or "" for f in self.FIELDS}
        for f, e in self.edits.items():
            e.setText(self.orig[f])
            e.setCursorPosition(0)
            e.setReadOnly(not self.can_write)
            e.setToolTip(self.orig[f] if len(self.orig[f]) > 40 else "")
        if tr.is_cue:
            self.note.setText(t("fi_cue_note"))
        elif not info.size:
            self.note.setText(t("fi_missing"))
        else:
            self.note.setText("" if self.can_write else t("fi_readonly"))

        live = self.win.fmt_info if self.win.engine.cur is tr else {}      # DTS, TrueHD: only the engine knows
        if not tg.rate and live:
            tg.rate, tg.channels = int(live.get("rate", 0) or 0), int(live.get("channels", 0) or 0)
        secs = tr.duration() or tg.length
        rg = [g for g in (info.gain_track and f"{t('fi_gain_track')} {info.gain_track}",
                          info.gain_album and f"{t('fi_gain_album')} {info.gain_album}") if g]
        rows = {"format": info.codec + (f" · {info.kind}" if info.kind else ""),
                "length": fmt_time(secs) + (f" ({t('cue_track')} {fmt_time(tr.start)})" if tr.is_cue else "") if secs else "",
                "quality": quality(tg, info.vbr),
                "size": f"{human_size(info.size)} ({info.size:,})".replace(",", " ") if info.size else "",
                "modified": time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(info.mtime)) if info.mtime else "",
                "gain": " · ".join(rg), "encoder": info.encoder, "played": self._plays()}
        for k, v in rows.items():
            self.tech[k].setText(v or "—")
        self.stars.set_rating(self.win.stats.rating(tr))

        self.pic = meta.embedded_picture(tr.path)
        self.folder_file = meta.folder_cover(tr.path)
        self.new_pic: bytes | None = None                    # None: as it is, b"": take it out of the file
        self._show_cover()

        self.lyr.setPlainText(lyrics.embedded(tr.path).replace("\r\n", "\n") if not tr.is_cue else "")
        self.lyr_orig = self.lyr.toPlainText()
        self.lyr.setReadOnly(not self.can_write)
        self.b_lyr.setEnabled(self.can_write)
        side = lyrics.sidecar(tr.path) if not tr.is_cue else ""
        self.lyr_note.setText(t("fi_lyr_side", os.path.basename(side)) if side else t("fi_lyr_tags"))

        sheet = info.cuesheet
        if tr.is_cue and tr.cue.lower().endswith(".cue"):
            try:
                with open(tr.cue, "rb") as f:
                    sheet = cue.decode(f.read(1 << 20))
            except OSError:
                pass
        self.cue.setPlainText(sheet)
        self.cue.setPlaceholderText(t("fi_no_cue"))
        self.raw.clear()
        for k, v in info.raw:
            it = QTreeWidgetItem([k, " ⏎ ".join(v.splitlines())[:500]])
            it.setToolTip(1, v[:1500])
            self.raw.addTopLevelItem(it)
        self.tabs.setTabText(3, t("fi_all") + (f" ({len(info.raw)})" if info.raw else ""))
        self.tabs.setTabText(1, t("fi_lyrics") + (" •" if self.lyr_orig or side else ""))
        self.tabs.setTabText(2, "CUE" + (" •" if sheet else ""))
        self._loading = False
        i, seq = self._place()
        self.b_prev.setEnabled(i > 0)
        self.b_next.setEnabled(0 <= i < len(seq) - 1)
        self._sync()

    def _plays(self) -> str:
        n = self.win.stats.plays(self.tr)
        return t("plays_n", n) if n else t("fi_never")

    def _place(self) -> tuple[int, list[Track]]:
        seq = [x for x in self.win.pl.tracks if not x.is_stream]
        return next((i for i, x in enumerate(seq) if x is self.tr), -1), seq

    def _rate(self, n: int):
        self.win.set_rating([self.tr], n)
        self.stars.set_rating(self.win.stats.rating(self.tr))

    # ── the cover ─────────────────────────────────────────────
    def _file_pic(self) -> bytes:
        """What the file holds (or will hold after «Save»)."""
        return self.pic if self.new_pic is None else self.new_pic

    def _cover_data(self) -> tuple[bytes, str]:
        inside = self._file_pic()
        if inside:
            return inside, t("fi_in_file")
        if self.folder_file:
            try:
                with open(self.folder_file, "rb") as f:
                    return f.read(), os.path.basename(self.folder_file)
            except OSError:
                pass
        return b"", ""

    def _show_cover(self):
        data, where = self._cover_data()
        self.cover.set_image(data or None)
        img = self.cover.src
        self.cover_note.setText(f"{img.width()}×{img.height()} · {human_size(len(data))} · {where}" if img is not None
                                else t("fi_no_cover"))
        self.embed.setChecked(bool(self._file_pic()))
        self.embed.setEnabled(self.can_write and bool(data))
        self.b_pick.setEnabled(self.can_write)
        self.b_export.setEnabled(img is not None)

    def _embed_clicked(self, on: bool):
        if on:
            data = as_cover(self._cover_data()[0] or self.pic)
            self.new_pic = None if data == self.pic else data
        else:
            self.new_pic = b"" if self.pic else None
        self._show_cover()
        self._sync()

    def pick_cover(self):
        p, _ = QFileDialog.getOpenFileName(self, t("fi_pick"), os.path.dirname(self.tr.path),
                                           f"{t('fi_images')} ({IMAGES})")
        if not p:
            return
        try:
            with open(p, "rb") as f:
                data = as_cover(f.read())
        except OSError:
            data = b""
        if not data:
            QMessageBox.warning(self, APP_TITLE, t("fi_bad_image", os.path.basename(p)))
            return
        self.set_cover(data)

    def set_cover(self, data: bytes):
        self.new_pic = None if data == self.pic else data
        self._show_cover()
        self._sync()

    def export_cover(self):
        data, _ = self._cover_data()
        ext = ".png" if meta.image_mime(data) == "image/png" else ".jpg"
        p, _f = QFileDialog.getSaveFileName(self, t("fi_export"), os.path.join(os.path.dirname(self.tr.path), "cover" + ext),
                                            f"{t('fi_images')} (*{ext})")
        if p:
            try:
                with open(p, "wb") as f:
                    f.write(data)
            except OSError as e:
                QMessageBox.warning(self, APP_TITLE, str(e))

    def lyrics_from_file(self):
        p, _ = QFileDialog.getOpenFileName(self, t("fi_lyr_file"), os.path.dirname(self.tr.path),
                                           f"{t('fi_lyrics')} (*.lrc *.txt)")
        if p:
            self.lyr.setPlainText(lyrics.read_text(p))

    # ── saving ────────────────────────────────────────────────
    def changes(self) -> dict:
        out = {f: e.text().strip() for f, e in self.edits.items() if e.text().strip() != self.orig[f].strip()}
        if self.lyr.toPlainText() != self.lyr_orig:
            out["lyrics"] = self.lyr.toPlainText()
        return out

    def dirty(self) -> bool:
        return self.can_write and (bool(self.changes()) or self.new_pic is not None)

    def _sync(self, *_):
        if not getattr(self, "_loading", True):
            self.b_save.setEnabled(self.dirty())

    def save(self) -> bool:
        if not self.dirty():
            return True
        vals, pic, path = self.changes(), self.new_pic, self.tr.path

        def write():
            if vals:
                meta.write(path, vals)
            if pic is not None:
                meta.write_picture(path, pic)
        err = self.win.write_tags(path, write)
        if err:
            QMessageBox.warning(self, APP_TITLE, t("tags_failed", err))
            return False
        self.load(self.tr)
        self.note.setText(t("fi_saved"))
        QTimer.singleShot(2500, self, lambda: self.note.text() == t("fi_saved") and self.note.setText(""))
        return True

    def _leave(self) -> bool:
        """Unsaved changes: save, drop or stay."""
        if not self.dirty():
            return True
        r = QMessageBox.question(self, APP_TITLE, t("fi_unsaved"),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        return self.save() if r == QMessageBox.Save else r == QMessageBox.Discard

    def step(self, d: int):
        i, seq = self._place()
        if i < 0 or not 0 <= i + d < len(seq) or not self._leave():
            return
        self.load(seq[i + d])
        self.win.select_track(self.tr)

    def reject(self):
        if self._leave():
            super().reject()

    def showEvent(self, e):
        winint.dark_title_bar(int(self.winId()), style.IS_DARK)
        super().showEvent(e)

    # ── the path bar ──────────────────────────────────────────
    def copy_path(self):
        QApplication.clipboard().setText(self.tr.path)
        self.note.setText(t("fi_copied"))

    def info_text(self) -> str:
        rows = [(t("tag_" + f), self.edits[f].text()) for f in self.FIELDS]
        rows += [(t("fi_" + k), self.tech[k].text()) for k in self.TECH if k != "played"]
        return "\n".join([self.tr.path] + [f"{k}: {v}" for k, v in rows if v and v != "—"])

    def copy_info(self):
        QApplication.clipboard().setText(self.info_text())
        self.note.setText(t("fi_copied"))

    def show_folder(self):
        if os.path.exists(self.tr.path):
            winint.show_in_explorer(self.tr.path)
