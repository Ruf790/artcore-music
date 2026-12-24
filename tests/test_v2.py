"""2.0: effects / balance / mono / speed, the spectrum, bookmarks, ratings and statistics, smart playlists,
playlists updated from their folders (at the start and on F5), duplicates."""
import os
import re
import shutil
import subprocess
import time

import pytest
from conftest import pump

from music import audio, config


# ── the filter chain ─────────────────────────────────────────
def test_balance_and_mono_filters():
    assert audio.balance_gains(0) == (1.0, 1.0)
    assert audio.balance_gains(-40) == (1.0, 0.6)
    assert audio.balance_gains(100) == (0.0, 1.0)
    assert audio.balance_filter({}, 2, "stereo") == ""
    f = audio.balance_filter({"balance": 50}, 6, "5.1(side)")
    assert f.startswith("lavfi=[pan=5.1(side)|c0=0.5000*c0|c1=1.0000*c1|c2=c2|c3=c3|c4=c4|c5=c5")
    m = audio.balance_filter({"mono": True}, 2, "stereo")
    assert "c0=0.5000*c0+0.5000*c1|c1=0.5000*c0+0.5000*c1" in m
    assert audio.balance_filter({"mono": True}, 1, "mono") == ""


def test_effects_chain():
    cfg = {"eq": [0] * 10, "fx_bass": 6, "fx_wide": 50, "fx_reverb": "hall", "fx_echo": True}
    c2 = audio.build(cfg, 2, "stereo")
    assert "bass=g=6" in c2 and "extrastereo=m=1.75" in c2 and c2.count("aecho") == 2
    c6 = audio.build(cfg, 6, "5.1")
    assert "extrastereo" not in c6                            # widening is for stereo only
    assert audio.build({"eq": [0] * 10}, 2, "stereo") == ""   # all off: nothing in the way


def test_spectrum_filter():
    assert len(audio.spec_bands(44100)) == 19
    assert max(audio.spec_bands(22050)) < 0.45 * 22050
    f = audio.spectrum_filter(6, "5.1(side)", 48000)
    assert f.startswith("@spec:lavfi=[asplit=2[o][x]") and "amerge=inputs=20" in f
    assert f.endswith("pan=5.1(side)|c0=c19|c1=c20|c2=c21|c3=c22|c4=c23|c5=c24]")
    md = {"lavfi.astats.1.RMS_level": "-30.5", "lavfi.astats.3.RMS_level": "-inf", "lavfi.astats.25.RMS_level": "-1"}
    assert audio.parse_spectrum(md, 3) == [-30.5, -120.0, -120.0]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_chain_runs_in_ffmpeg():
    """Every filter string is valid for this ffmpeg; the spectrum finds a 440 Hz tone near 440 Hz."""
    src = "aevalsrc=0.3*sin(2*PI*440*t)|0.3*sin(2*PI*440*t):c=stereo:s=44100:d=1"
    cfg = {"eq": [2] * 10, "fx_bass": 6, "fx_wide": 40, "fx_reverb": "room", "fx_echo": True, "balance": -30,
           "mono": True}
    graphs = re.findall(r"lavfi=\[(.*?)\](?=,|$)", audio.build(cfg, 2, "stereo"))
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", src, "-af",
                        ",".join(graphs), "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    spec = audio.spectrum_filter(2, "stereo", 44100)[len("@spec:lavfi=["):-1]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "lavfi", "-i", src, "-filter_complex",
                        "[0:a]" + spec + ",ametadata=mode=print[out]", "-map", "[out]", "-f", "null", "-"],
                       capture_output=True, text=True)
    lines = [ln.split("] ", 1)[1] for ln in r.stderr.splitlines() if "lavfi.astats" in ln]
    md = dict(ln.split("=", 1) for ln in lines[-21:])
    vals = audio.parse_spectrum(md, 19)
    assert audio.SPEC_BANDS[vals.index(max(vals))] in (355, 500)


# ── library ──────────────────────────────────────────────────
def test_stats_ratings_bookmarks(data_dir):
    from music.library import Bookmarks, Stats
    from music.playlist import Track
    a = Track("/m/a.mp3", title="A", artist="Angerfist", length=300)
    b = Track("/m/b.mp3", title="B", artist="Angerfist", length=20)
    r = Track("http://radio/x", title="R")
    s = Stats()
    s.start(a)
    got = [s.listen(a, 1.0) for _ in range(40)]
    assert got.index(True) == 29 and s.plays(a) == 1          # 30 s
    s.start(b)
    assert [s.listen(b, 1.0) for _ in range(12)].index(True) == 9    # a short track: half of it
    s.start(a)
    for _ in range(31):
        s.listen(a, 1.0)
    assert s.plays(a) == 2
    s.listen(r, 3.0)                                            # radio: time, no track
    assert s.listened(1) == 40 + 12 + 31 + 3 and len(s.tracks) == 2
    assert not s.listen(a, 30.0)                                # a jump is not listening
    assert s.top_artists() == [("Angerfist", 3, 83.0)]
    assert [x[0].title for x in s.top_tracks()] == ["A", "B"]
    s.set_rating(b, 5)
    s.set_rating(a, 3)
    assert [x.title for x in s.rated(4)] == ["B"]
    assert s.forgotten(30) == []
    assert [x.title for x in s.forgotten(30, now=time.time() + 40 * 86400)] == ["A", "B"]
    s.save()
    s2 = Stats()
    assert s2.rating(b) == 5 and s2.plays(a) == 2

    bm = Bookmarks()
    bm.add(a, 61.2)
    bm.add(a, 61.6)                                             # the same place: replaced
    bm.add(a, 10)
    bm.add(b, 5)
    assert [x["pos"] for x in bm.for_track(a)] == [10.0, 61.6]
    assert Bookmarks().track_of(Bookmarks().for_track(b)[0]).title == "B"
    assert bm.clear_track(a) == 2 and len(Bookmarks().items) == 1


def test_folders_and_duplicates(tmp_path):
    from music.playlist import Playlist, expand, scan_folders
    d = tmp_path / "Music"
    (d / "sub").mkdir(parents=True)
    for n in ("a.mp3", "sub/b.flac"):
        (d / n).write_bytes(b"x")
    p = Playlist()
    p.add(expand([str(d)]))
    p.add_folders([str(d), str(d), str(d / "a.mp3")])
    assert p.folders == [str(d)]
    (d / "c.mp3").write_bytes(b"x")
    os.remove(d / "a.mp3")
    new, gone = scan_folders(p.folders, p.tracks)
    assert [os.path.basename(x.path) for x in new] == ["c.mp3"] and len(gone) == 1
    # an unplugged drive: nothing is taken away
    assert scan_folders([str(tmp_path / "nowhere")], p.tracks) == ([], [])
    p.add(expand([str(d / "sub" / "b.flac")]))
    assert len(p.duplicates()) == 1


# ── the window ───────────────────────────────────────────────
def _win(mpvmod, **over):
    from music.window import MainWindow
    cfg = config.load()
    cfg.update(media_keys=False, check_updates=False)
    cfg.update(over)
    w = MainWindow(mpvmod, cfg)
    w.show()
    return w


def test_effects_speed_and_spectrum(qapp, mpvmod, media, data_dir):
    w = _win(mpvmod, fx_bass=6, fx_reverb="room", fx_echo=True, balance=-20, mono=True, fx_wide=30)
    errors = []
    w.engine.error.connect(errors.append)
    w.open_paths([os.path.join(media, "Stereo Album")])
    assert pump(qapp, 4, lambda: w.engine.deck.af and "bass=g=6" in w.engine.deck.af)
    assert "aecho" in w.engine.deck.af and "pan=stereo" in w.engine.deck.af and not errors
    # spectrum under the cover: the band filters come in, the bars move, the 440 Hz tone is in its band
    w._set_meters_style("spectrum")
    assert w.spectrum.isVisible() and not w.meters.isVisible() and w.cfg["_spectrum"]
    assert pump(qapp, 4, lambda: "@spec" in (w.engine.deck.af or "") and max(w.spec.bands or [-99]) > -50)
    vals = w.engine.spectrum()
    assert len(vals) == len(audio.spec_bands(w.engine.deck.rate))
    w.toggle_spectrum()
    assert w.spec_win.isVisible()
    w.spec_win.view.grab()
    w.spectrum.grab()
    w.toggle_spectrum()
    w._set_meters_style("bars")
    assert pump(qapp, 2, lambda: "@spec" not in (w.engine.deck.af or "")) and not w.cfg["_spectrum"]
    # speed
    w.set_speed(1.5)
    assert w.engine.deck.m.speed == 1.5 and w.b_speed.text() == "1.5×" and w.b_speed.objectName() == "on"
    w.set_speed(9)
    assert w.cfg["speed"] == 2.0
    w.set_speed(1.0)
    assert w.b_speed.objectName() == "ctl"
    # the dialog: Cancel puts everything back
    from music.dialogs import EffectsDialog
    d = EffectsDialog(w.cfg, w)
    d.changed.connect(w.apply_audio)
    d.speed_changed.connect(lambda v: w.set_speed(v, quiet=True))
    d.show()
    d._reset()
    assert w.cfg["fx_bass"] == 0 and w.cfg["speed"] == 1.0 and not w.cfg["mono"]
    d.reject()
    assert w.cfg["fx_bass"] == 6 and w.cfg["mono"]
    assert not errors
    w.close()


def test_bookmarks_ratings_and_stats(qapp, mpvmod, media, data_dir):
    from music.window import COL_RATE
    w = _win(mpvmod)
    w.open_paths([os.path.join(media, "Stereo Album")])
    tr = w.pl.tracks
    assert pump(qapp, 3, lambda: w.engine._last_pos[0] > 1.0)
    w.add_bookmark()
    assert len(w.bookmarks.for_track(tr[0])) == 1 and len(w.seekbar.marks) == 1
    pos = w.seekbar.marks[0]
    # a play counts after half of a short track (4 s → 2 s)
    assert pump(qapp, 4, lambda: w.stats.plays(tr[0]) == 1)
    # rating from the keyboard path and from the menu path
    w.view.clearSelection()
    w.items[tr[1].uid].setSelected(True)
    w.set_rating(w._selected_tracks(), 5)
    assert w.stats.rating(tr[1]) == 5 and w.items[tr[1].uid].text(COL_RATE) == "★★★★★"
    w.set_rating([tr[1]], 0)
    assert w.items[tr[1].uid].text(COL_RATE) == "☆☆☆☆☆"
    w.set_rating([tr[2]], 4)
    # smart playlists
    w.open_library_tab("rated")
    assert [x.title for x in w.pl.tracks] == ["Третий"] and w.pl.kind == "rated"
    w.open_library_tab("top")
    assert w.pl.tracks and w.pl.tracks[0].title == "Первый трек"
    # a bookmark of a track in another tab: back to it, from its place
    w.new_tab("Other")
    w.engine.stop()
    b = w.bookmarks.for_track(tr[0])[0]
    w.open_bookmark(b)
    assert pump(qapp, 2, lambda: w.engine.cur is not None and w.engine.cur.path == tr[0].path
                and abs(w.engine._last_pos[0] - pos) < 1.0)
    # statistics window
    from music.dialogs import StatsDialog
    d = StatsDialog(w.stats, w)
    d.show()
    pump(qapp, 0.1)
    d.reject()
    assert w.stats.listened(1) > 2
    w.close()
    from music.library import Stats
    assert Stats().plays(tr[0]) >= 1                           # saved on close


def test_playlist_follows_its_folder(qapp, mpvmod, media, data_dir, tmp_path):
    src = os.path.join(media, "Stereo Album")
    d = tmp_path / "Album"
    shutil.copytree(src, d)
    w = _win(mpvmod, confirm_clear=False, skip_dups=False)
    w.open_paths([str(d)], play=False)
    assert w.pl.folders == [str(d)] and len(w.pl.tracks) == 3
    shutil.copy(os.path.join(media, "Misc", sorted(os.listdir(os.path.join(media, "Misc")))[0]), d / "zz new.mp3")
    os.remove(d / sorted(os.listdir(src))[1])
    toasts = []
    orig = w.toast.show_text
    w.toast.show_text = lambda text, *a: (toasts.append(text), orig(text, *a))
    w.refresh_folders()                                         # F5
    assert pump(qapp, 5, lambda: any(x.path.endswith("zz new.mp3") for x in w.pl.tracks))
    assert len(w.pl.tracks) == 3 and len(w.items) == 3
    assert pump(qapp, 1, lambda: any("добавлено 1, убрано 1" in x for x in toasts))
    w.refresh_folders()                                         # nothing new now
    assert pump(qapp, 5, lambda: any("Изменений в папках нет" in x for x in toasts))
    w.new_tab("Empty")
    w.refresh_folders()
    assert any("не из папок" in x for x in toasts)
    w.tabbar.setCurrentIndex(0)
    # duplicates (skip_dups off): added twice, cleaned once
    w.add_paths([str(d / sorted(os.listdir(d))[0])])
    assert len(w.pl.tracks) == 4
    w.remove_duplicates()
    assert len(w.pl.tracks) == 3
    # the folders stay with the tab after a restart
    w.save_session()
    assert config.load_session()["tabs"][0]["folders"] == [str(d)]
    w.close()


def test_folders_checked_once_at_the_start(qapp, mpvmod, media, data_dir, tmp_path):
    """No polling: the folders are looked into once after the start, then only on F5."""
    d = tmp_path / "Album"
    shutil.copytree(os.path.join(media, "Stereo Album"), d)
    w = _win(mpvmod, confirm_clear=False)
    w.open_paths([str(d)], play=False)
    w.save_session()
    w.close()
    shutil.copy(d / sorted(os.listdir(d))[0], d / "zz later.mp3")      # added while the player was closed
    w2 = _win(mpvmod)
    assert w2.restore_session() is not False
    assert pump(qapp, 8, lambda: any(x.path.endswith("zz later.mp3") for x in w2.pl.tracks))
    shutil.copy(d / sorted(os.listdir(d))[0], d / "zz even later.mp3")
    pump(qapp, 3)
    assert not any(x.path.endswith("zz even later.mp3") for x in w2.pl.tracks)   # no timer picks it up
    w2.close()


def _radio(monkeypatch, w):
    monkeypatch.setattr(w.engine, "play", lambda *a, **k: None)          # no network here
    w.add_paths(["http://radio.example.com/live"])


@pytest.mark.parametrize("how", ["clear", "close_tab", "delete"])
def test_cleared_playlist_forgets_its_folder(qapp, mpvmod, media, data_dir, tmp_path, monkeypatch, how):
    """2.0.1: the playlist of D:\\mp3 was removed, a radio station added — and the music came back."""
    d = tmp_path / "mp3"
    shutil.copytree(os.path.join(media, "Stereo Album"), d)
    w = _win(mpvmod, confirm_clear=False)
    w.open_paths([str(d)], play=False)
    assert w.pl.folders and len(w.pl.tracks) == 3
    if how == "clear":
        w.clear_playlist()
    elif how == "close_tab":
        w.close_tab(0)                                         # the last tab is cleared, not closed
    else:
        w.view.selectAll()
        w.remove_selected()
    assert not w.pl.tracks and not w.pl.folders
    _radio(monkeypatch, w)
    w.refresh_folders(start=True)
    pump(qapp, 1)
    assert [x.path for x in w.pl.tracks] == ["http://radio.example.com/live"]
    w.close()


def test_cleared_while_the_folders_are_read(qapp, mpvmod, media, data_dir, tmp_path, monkeypatch):
    from music.playlist import scan_folders
    d = tmp_path / "mp3"
    shutil.copytree(os.path.join(media, "Stereo Album"), d)
    w = _win(mpvmod, confirm_clear=False)
    w.open_paths([str(d)], play=False)
    late = (w.pl, *scan_folders([str(d)], []))                  # the thread found everything …
    w.clear_playlist()                                          # … and meanwhile the list was cleared
    _radio(monkeypatch, w)
    w._apply_folder_changes(([late], False))
    assert len(w.pl.tracks) == 1 and w.pl.tracks[0].is_stream
    w.close()


def test_a_removed_track_stays_removed(qapp, mpvmod, media, data_dir, tmp_path):
    d = tmp_path / "mp3"
    shutil.copytree(os.path.join(media, "Stereo Album"), d)
    w = _win(mpvmod, confirm_clear=False)
    w.open_paths([str(d)], play=False)
    out = w.pl.tracks[1]
    w.items[out.uid].setSelected(True)
    w.remove_selected()
    w.save_session()
    w.close()
    w2 = _win(mpvmod, confirm_clear=False)
    w2.restore_session()
    w2.refresh_folders()
    assert pump(qapp, 5, lambda: not w2._watching)
    assert len(w2.pl.tracks) == 2 and w2.pl.folders == [str(d)]
    w2.add_paths([str(d)])                                      # the folder added again: everything is back
    assert len(w2.pl.tracks) == 3 and not w2.pl.dropped
    w2.close()


def test_session_of_2_0_0_with_a_cleared_folder(qapp, mpvmod, media, data_dir):
    config.save_session({"tabs": [{"name": "Radio", "kind": "", "folders": [os.path.join(media, "Stereo Album")],
                                   "tracks": [{"path": "http://radio.example.com/live", "title": "FM"}]}],
                         "view": 0, "playing_tab": 0, "current": -1})
    w = _win(mpvmod)
    w.restore_session()
    assert w.pl.folders == [] and len(w.pl.tracks) == 1
    w.close()
