"""2.1: the «File information» window, tags / covers / lyrics written to real files, the format line, playlist tools."""
import os
import shutil
import subprocess

import pytest
from conftest import pump
from test_ui import _win

from music import lyrics, meta

FORMATS = {"a.mp3": ["-c:a", "libmp3lame"], "a.flac": ["-c:a", "flac"], "a.m4a": ["-c:a", "aac"], "a.wav": [],
           "a.opus": ["-c:a", "libopus"], "a.wv": ["-c:a", "wavpack"], "a.wma": ["-c:a", "wmav2"], "a.aiff": []}


def picture(tmp_path, name="art.png", size="320x320", color="red") -> bytes:
    p = str(tmp_path / name)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={color}:s={size}", "-frames:v", "1", p],
                   check=True)
    return open(p, "rb").read()


def decoded(path) -> bytes:
    """The sound of a file, to see that writing tags did not touch it."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a", "-f", "md5", "-"], check=True,
                          capture_output=True).stdout


@pytest.mark.parametrize("name", FORMATS)
def test_write_everything(tmp_path, name):
    p = str(tmp_path / name)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=2:r=44100", *FORMATS[name], p], check=True)
    before = decoded(p)
    vals = dict(title="Имя", artist="A", album="B", albumartist="C", year="2014", track="3", disc="2", genre="Jungle",
                composer="К. Омпозитор", comment="Заметка", lyrics="строка 1\nстрока 2")
    art = picture(tmp_path)
    meta.write(p, vals)
    meta.write_picture(p, art)
    tg = meta.read(p)
    assert {k: getattr(tg, k) for k in vals if k != "lyrics"} == {k: v for k, v in vals.items() if k != "lyrics"}
    assert lyrics.embedded(p).replace("\r\n", "\n") == vals["lyrics"]
    info = meta.inspect(p)
    assert info.writable and info.kind and info.size == os.path.getsize(p) and info.raw
    assert tg.has_picture
    assert meta.embedded_picture(p) == art
    assert decoded(p) == before                         # the sound is the same
    meta.write_picture(p, b"")
    meta.write(p, {"comment": "", "lyrics": ""})
    tg = meta.read(p)
    assert not tg.has_picture and meta.embedded_picture(p) == b"" and tg.comment == "" and tg.title == "Имя"
    assert lyrics.embedded(p) == ""


def test_formats_without_tags(media, tmp_path):
    for n in ("02 ac3.ac3", "03 dts.dts"):
        info = meta.inspect(os.path.join(media, "Surround", n))
        assert not info.writable and info.size > 0
    assert meta.inspect(str(tmp_path / "none.mp3")).size == 0
    with pytest.raises(ValueError):
        meta.write_picture(os.path.join(media, "Stereo Album", "01 - Первый трек.mp3"), b"not a picture")


@pytest.fixture()
def album(media, tmp_path):
    d = tmp_path / "Album"
    shutil.copytree(os.path.join(media, "Stereo Album"), d)
    return str(d)


def test_window_edits_the_playing_file(qapp, mpvmod, album, data_dir, tmp_path):
    from music.fileinfo import FileInfoDialog
    w = _win(mpvmod)
    long = os.path.join(album, "00 - long.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=60", "-metadata", "title=Long",
                    "-metadata", "artist=X", long], check=True)
    w.open_paths([album])
    pump(qapp, 0.5)
    tr = next(x for x in w.pl.tracks if x.path == long)
    w.play_uid(tr.uid, 20)
    assert pump(qapp, 5, lambda: w._last_pos[0] > 20.3)
    d = FileInfoDialog(w, tr)
    assert d.edits["title"].text() == "Long" and d.can_write and not d.b_save.isEnabled()
    assert "MP3 · ID3v2" in d.tech["format"].text() and "44100" in d.tech["quality"].text()
    assert "(" not in d.tech["quality"].text()
    d.edits["title"].setText("Новое имя")
    d.set_cover(picture(tmp_path, "new.png", "700x700", "green"))       # moves the sound in the file
    d.lyr.setPlainText("ла-ла")
    d._sync()
    assert d.dirty() and d.b_save.isEnabled() and "700×700" in d.cover_note.text()
    started = []
    w.engine.track_changed.connect(started.append)
    assert d.save()
    assert not d.dirty() and d.embed.isChecked() and d.lyr.toPlainText() == "ла-ла"
    assert meta.read(long).title == "Новое имя" and meta.image_mime(meta.embedded_picture(long)) == "image/png"
    # it plays on from the same place, the window and the list follow, no new play is counted
    pos = w._last_pos[0]
    assert pump(qapp, 5, lambda: w._last_pos[0] > pos + 0.4 and w._last_pos[0] < pos + 6)
    assert w.engine.cur is tr and not w.engine.stopped and not w.engine.paused and started == []
    assert w.t_title.text() == "Новое имя" and w.cover.has_image()
    assert w.items[tr.uid].text(1) == "Новое имя"
    d.embed.click()                                                      # take the cover out again
    assert d.dirty() and d.save() and meta.embedded_picture(long) == b""
    d.deleteLater()
    w.close()


def test_window_paused_and_other_file(qapp, mpvmod, album, data_dir):
    w = _win(mpvmod)
    w.open_paths([album])
    pump(qapp, 0.8)
    w.engine.set_paused(True)
    pump(qapp, 0.3)
    pos = w._last_pos[0]
    cur, other = w.engine.cur, w.pl.tracks[1]
    assert w.write_tags(cur.path, lambda: meta.write(cur.path, {"genre": "Jungle"})) == ""
    pump(qapp, 1.0)
    assert w.engine.paused and w.engine.cur is cur and abs(w._last_pos[0] - pos) < 0.5 and cur.genre == "Jungle"
    assert w.write_tags(other.path, lambda: meta.write(other.path, {"title": "Next one"})) == ""     # queued gapless
    assert other.title == "Next one"

    def bad():
        raise OSError("disk is full")
    assert w.write_tags(cur.path, bad) == "disk is full"                  # an error: playback still comes back
    pump(qapp, 0.6)
    w.engine.set_paused(False)
    assert pump(qapp, 8, lambda: w.engine.cur is other)                  # and gapless goes on to the next track
    w.close()


def test_window_steps_cue_and_unsaved(qapp, mpvmod, media, album, data_dir, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from music.fileinfo import FileInfoDialog
    w = _win(mpvmod)
    w.open_paths([album, os.path.join(media, "CUE Album"), "http://127.0.0.1:9/radio"], play=False)
    pump(qapp, 0.5)
    files = [x for x in w.pl.tracks if not x.is_stream]
    d = FileInfoDialog(w, files[0])
    assert not d.b_prev.isEnabled() and d.b_next.isEnabled()
    asked = []
    answer = [QMessageBox.Cancel]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(1) or answer[0])
    d.edits["artist"].setText("Другой")
    d.step(1)
    assert d.tr is files[0] and len(asked) == 1                           # Cancel: stays
    answer[0] = QMessageBox.Discard
    d.step(1)
    assert d.tr is files[1] and meta.read(files[0].path).artist == "ArtCore Band"
    c = next(x for x in files if x.is_cue and x.title == "Кукушка")
    d.load(c)
    assert not d.can_write and d.edits["title"].text() == "Кукушка" and d.edits["title"].isReadOnly()
    assert "Группа крови" in d.cue.toPlainText() and not d.dirty()
    d.load(files[-1])
    assert not d.b_next.isEnabled()                                      # the radio is not a file
    d.load(files[0])
    assert "ArtCore Band" in d.info_text() and files[0].path in d.info_text()
    d.reject()
    w.file_info(w.pl.tracks[-1])                                         # radio: a message, no window
    w.close()


def test_format_line_and_old_session(qapp, mpvmod, media, data_dir):
    from music import config
    w = _win(mpvmod)
    w.open_paths([os.path.join(media, "Surround"), os.path.join(media, "CUE Album")], play=False)
    assert pump(qapp, 5, lambda: all(x.size for x in w.pl.tracks))
    flac = next(x for x in w.pl.tracks if x.title == "FLAC 5.1")
    assert flac.details().startswith("FLAC · 24/96 kHz · ") and flac.details().endswith(" MB")
    c = next(x for x in w.pl.tracks if x.is_cue)
    assert "kHz" in c.details() and "MB" not in c.details()
    h = w.view.visualItemRect(w.items[w.pl.tracks[1].uid]).height()
    w.cfg["row_details"] = False
    w._apply_view_options()
    pump(qapp, 0.3)
    assert w.view.visualItemRect(w.items[w.pl.tracks[1].uid]).height() < h
    w.close()
    s = config.load_session()                                            # as 2.0 saved it: no format fields
    for x in s["tabs"][0]["tracks"]:
        for k in ("rate", "bits", "kbps", "size"):
            x.pop(k)
        x["title"] = x["title"] or "kept"
    config.save_session(s)
    w = _win(mpvmod)
    assert w.restore_session()
    assert pump(qapp, 5, lambda: all(x.size for x in w.pl.tracks))
    assert any(x.title == "kept" for x in w.pl.tracks)                   # the names were not read again
    w.close()


def test_playlist_tools(qapp, mpvmod, album, data_dir):
    from PySide6.QtWidgets import QApplication
    w = _win(mpvmod)
    w.open_paths([album], play=False)
    assert pump(qapp, 5, lambda: all(x.size for x in w.pl.tracks))
    pump(qapp, 0.3)
    w.view.selectAll()
    assert "выбрано 3" in w.pl_count.text() and ("МБ" in w.pl_count.text() or "КБ" in w.pl_count.text())
    w.copy_files()
    assert len(QApplication.clipboard().mimeData().urls()) == 3
    p = w.new_tab("Другой", switch=False)
    w.send_to(p)
    assert [x.path for x in p.tracks] == [x.path for x in w.pl.tracks]
    assert not {x.uid for x in p.tracks} & {x.uid for x in w.pl.tracks}
    w.play_uid(w.pl.tracks[0].uid)
    pump(qapp, 0.3)
    assert w.rate_row.isVisible()
    w.stars.picked.emit(4)
    assert w.stats.rating(w.engine.cur) == 4 and w.stars.rating == 4
    w._toggle_fav_current()
    assert w.favs.has(w.engine.cur)
    w.close()


def test_small_window_does_not_overlap(qapp, mpvmod, album, data_dir):
    w = _win(mpvmod)
    w.open_paths([album])
    pump(qapp, 0.6)
    for size in ((760, 480), (900, 620), (1180, 720)):
        w.resize(*size)
        pump(qapp, 0.3)
        last = None
        for x in (w.cover, w.t_title, w.t_artist, w.t_album, w.rate_row, w.t_format, w.meters, w.t_next):
            if x.isVisible():
                g = x.geometry()
                assert last is None or g.top() >= last, (size, x.objectName())
                last = g.bottom()
        assert last <= w.now_panel.height()
        assert w.view.columnWidth(1) >= 110, size
    assert not w.view.isColumnHidden(6) and not w.view.isColumnHidden(2)
    w.close()
