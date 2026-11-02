"""New songs in SongMap Studio: the templates, the `song` line rewrite and POST /api/new."""
import pytest

pytest.importorskip("fastapi")

from songmap.gui import new_song
from songmap.gui.project import Project

SONG = """song "Remix" 120 4/4 C fps=30 seed=3 tail=1
chords C Am F G
verse 2 | keys:hold bass:sub dyn=mf
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from songmap.gui import project as project_mod
    from songmap.gui import server
    monkeypatch.setattr(project_mod, "ROOT", str(tmp_path))
    monkeypatch.setattr(server, "ROOT", str(tmp_path))
    monkeypatch.setattr(server, "_projects", {})
    (tmp_path / "songs").mkdir()
    (tmp_path / "songs" / "a.sm").write_text(SONG, encoding="utf-8")
    return TestClient(server.app)


@pytest.mark.parametrize("t", new_song.templates(), ids=lambda t: t["id"])
def test_every_template_checks_ok(t, tmp_path):
    assert t["title"] and t["about"] and t["tempo"] and t["meter"] and t["key"]
    assert not t["text"].startswith("# template:")
    res = Project(str(tmp_path / "t.sm"), t["text"]).check()
    assert res["ok"], res


def test_retitle_overrides_the_song_line_and_keeps_the_rest():
    out = new_song.retitle(SONG, title='My "song"', tempo="90")
    assert out.splitlines()[0] == "song \"My 'song'\" 90 4/4 C fps=30 seed=3 tail=1"
    assert out.splitlines()[1:] == SONG.splitlines()[1:]
    assert new_song.retitle(SONG, key="D dorian").startswith('song "Remix" 120 4/4 "D dorian" fps=30')
    assert new_song.retitle(SONG) == SONG
    quoted = 'song "X" 100 4/4 "D dorian" fps=30\n'
    assert new_song.retitle(quoted, meter="3/4") == 'song "X" 100 3/4 "D dorian" fps=30\n'


def test_api_lists_templates_and_creates_from_one(client):
    ts = client.get("/api/templates").json()
    assert ts[0]["id"] == "00_blank" and {"02_pop_song", "04_golden"} <= {t["id"] for t in ts}
    r = client.post("/api/new", json={"path": "songs/sketches/b.sm", "template": "02_pop_song",
                                      "title": "Bee", "tempo": "100", "key": "A"}).json()
    assert r["path"] == "songs/sketches/b.sm" and r["check"]["ok"]
    assert r["text"].startswith('song "Bee" 100 4/4 A ')
    assert client.get("/api/project", params={"path": "songs/sketches/b.sm"}).json()["text"] == r["text"]


def test_api_new_copies_text_and_refuses_existing_files(client):
    r = client.post("/api/new", json={"path": "songs/a_copy.sm", "text": SONG, "title": "Remix 2"}).json()
    assert r["text"] == SONG.replace('"Remix"', '"Remix 2"')
    assert client.post("/api/new", json={"path": "songs/a.sm"}).status_code == 409
    assert client.post("/api/new", json={"path": "songs/c.sm", "template": "nope"}).status_code == 404
    assert client.post("/api/new", json={"path": "songs/c.txt"}).status_code == 400
    assert client.post("/api/new", json={"path": "songs/d.sm"}).json()["check"]["ok"]


def test_a_new_key_moves_the_chords_by_scale_degree():
    pop = new_song.template("02_pop_song")["text"]
    chords = lambda t: next(ln for ln in t.splitlines() if ln.startswith("chords"))
    assert chords(new_song.retitle(pop, key="A")) == "chords A E F#m D"
    assert chords(new_song.retitle(pop, key="Eb")) == "chords Eb Bb Cm Ab"
    assert chords(new_song.retitle(pop, key="Am")) == "chords Am Em F Dm"    # I V vi IV -> i v VI iv
    out = new_song.retitle('song "x" 90 4/4 Am\nchords Am F C G /2\nv 2 | prog="Am7:2 E7/G#:1 N.C.:1"\n', key="C")
    assert out.splitlines()[1:] == ["chords C Am Em Bdim /2", 'v 2 | prog="Cmaj7:2 G7/B:1 N.C.:1"']
    golden = new_song.retitle(new_song.template("04_golden")["text"], key="D")
    assert chords(golden) == "chords D Dg Bm G" and Project("g.sm", golden).check()["ok"]


@pytest.mark.parametrize("key", ["A", "Am", "E minor"])
def test_a_transposed_pop_song_still_checks(key, tmp_path):
    text = new_song.retitle(new_song.template("02_pop_song")["text"], key=key)
    assert Project(str(tmp_path / "p.sm"), text).check()["ok"]
