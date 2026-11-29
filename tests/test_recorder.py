"""Recording the radio (a local ICY server), the ICY splitter, file names; the A-B rules."""
import os

from conftest import pump

from music.engine import ab_loops, ab_next
from music.recorder import IcySplitter, Recorder, ext_for, parse_icy_title, safe_name, unique_path


def test_ab_rules():
    assert ab_next(-1, -1, 30) == (30, -1)
    assert ab_next(30, -1, 45) == (30, 45)
    assert ab_next(30, -1, 30.2) == (-1, -1)          # B right at A: off
    assert ab_next(30, -1, 10) == (-1, -1)            # B before A: off
    assert ab_next(30, 45, 40) == (-1, -1)            # the third press: off
    assert ab_loops(30, 45, 45.01)
    assert not ab_loops(30, 45, 44.9)
    assert not ab_loops(30, -1, 100)


def test_icy_titles():
    assert parse_icy_title("StreamTitle='Angerfist - Raise Your Fist';StreamUrl='';\0\0") == "Angerfist - Raise Your Fist"
    assert parse_icy_title("StreamTitle='Rock 'n' Roll';") == "Rock 'n' Roll"
    assert parse_icy_title("StreamUrl='x';") is None


def _block(s: str) -> bytes:
    b = s.encode()
    n = (len(b) + 15) // 16
    return bytes([n]) + b.ljust(n * 16, b"\0")


def test_splitter_in_odd_pieces():
    stream = (b"\1" * 8 + _block("StreamTitle='A - One';") + b"\2" * 8 + b"\0" + b"\3" * 8
              + _block("StreamTitle='A - One';") + b"\4" * 8 + _block("StreamTitle='Б - Два';") + b"\5" * 3)
    audio, titles = bytearray(), []
    sp = IcySplitter(8, audio.extend, titles.append)
    i = 0
    for n in (3, 7, 1, 19, 2, 40, 5, 1000):
        sp.feed(stream[i:i + n])
        i += n
    assert bytes(audio) == b"\1" * 8 + b"\2" * 8 + b"\3" * 8 + b"\4" * 8 + b"\5" * 3
    assert titles == ["A - One", "Б - Два"]
    plain = bytearray()
    IcySplitter(0, plain.extend, titles.append).feed(b"abc")
    assert plain == b"abc"


def test_names(tmp_path):
    assert safe_name('AC/DC - Back In Black?') == "AC_DC - Back In Black_"
    assert safe_name("  ...  ") == "radio"
    assert safe_name("CON") == "_CON"
    assert len(safe_name("x" * 300)) == 120
    assert ext_for("audio/aacp") == "aac"
    assert ext_for("audio/mpeg") == "mp3"
    assert ext_for("application/ogg") == "ogg"
    assert ext_for(None) == "mp3"
    open(tmp_path / "a.mp3", "wb").close()
    assert unique_path(str(tmp_path), "a", "mp3").endswith("a (2).mp3")


def _record(qapp, url, tmp_path, per_track, secs):
    r = Recorder(str(tmp_path))
    done = []
    r.finished.connect(lambda n, folder, err: done.append((n, folder, err)))
    r.start(url, "Test FM", per_track)
    pump(qapp, secs)
    assert r.active and r.bytes > 0
    r.stop()
    assert pump(qapp, 3, lambda: done)
    return done[0]


def test_record_one_file(qapp, icy_server, tmp_path):
    url, _ = icy_server
    n, folder, err = _record(qapp, url, tmp_path, False, 2.5)
    assert (n, err) == (1, "")
    files = os.listdir(folder)
    assert len(files) == 1 and files[0].startswith("Test FM ") and files[0].endswith(".mp3")
    data = open(os.path.join(folder, files[0]), "rb").read()
    assert len(data) > 4096 and b"StreamTitle" not in data          # the metadata is taken out


def test_record_by_tracks(qapp, icy_server, tmp_path):
    url, _ = icy_server
    n, folder, err = _record(qapp, url, tmp_path, True, 5)
    files = sorted(os.listdir(folder))
    assert err == "" and n == len(files) >= 3
    assert "DJ Test - Track 1.mp3" in files and "DJ Test - Track 2.mp3" in files
    assert any(f.startswith("Test FM ") for f in files)                 # before the first title


def test_station_goes_off_air(qapp, icy_server, tmp_path):
    url, stop = icy_server
    r = Recorder(str(tmp_path))
    done = []
    r.finished.connect(lambda n, folder, err: done.append((n, err)))
    r.start(url, "Test FM", False)
    pump(qapp, 1.5)
    stop()
    assert pump(qapp, 30, lambda: done)
    assert done[0][0] == 1


def test_bad_station(qapp, tmp_path):
    r = Recorder(str(tmp_path))
    done = []
    r.finished.connect(lambda n, folder, err: done.append((n, err)))
    r.start("http://127.0.0.1:9/", "Nothing", False)
    assert pump(qapp, 10, lambda: done)
    assert done[0][0] == 0 and done[0][1]
