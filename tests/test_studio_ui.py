"""The Studio in a real browser: the built web app against a live server, on songs in a temporary folder.

Needs `pip install -e .[dev,gui,ui]` and a browser (an installed Chrome or Edge, or `playwright install chromium`).
Without them the file is skipped, unless SONGMAP_REQUIRE_UI is set (CI sets it, so a missing browser fails there).
"""
import os
import re
import socket
import threading
import time

import pytest

REQUIRED = bool(os.environ.get("SONGMAP_REQUIRE_UI"))


def skip(why):
    (pytest.fail if REQUIRED else pytest.skip)(why, **({"pytrace": False} if REQUIRED else {"allow_module_level": True}))


try:
    import uvicorn
    from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
except ImportError as e:
    skip(f"no {e.name}")

SONG = """song "First light" 120 4/4 C seed=4 tail=1
inst keys=clean/organ bass=clean/bass
chords C F
verse 2 | keys:hold bass:roots dyn=mf
lift 2 | keys:hold bass:roots drums:half dyn=f
mix keys -3 | bass -2
"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        found = None
        for how in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                found = p.chromium.launch(headless=True, args=["--mute-audio", "--autoplay-policy=no-user-gesture-required"], **how)
                break
            except PlaywrightError:
                continue
        if found is None:
            (pytest.fail if REQUIRED else pytest.skip)("no browser for playwright")
        yield found
        found.close()


@pytest.fixture()
def studio(tmp_path, monkeypatch, browser):
    """(page, folder): the Studio open on songs/first.sm. Fails the test if the page throws an error."""
    from songmap.gui import project, server
    monkeypatch.setattr(project, "ROOT", str(tmp_path))
    monkeypatch.setattr(server, "ROOT", str(tmp_path))
    monkeypatch.setattr(server, "_projects", {})
    (tmp_path / "songs").mkdir()
    (tmp_path / "songs" / "first.sm").write_text(SONG, encoding="utf-8", newline="\n")
    (tmp_path / "songs" / "second.sm").write_text(SONG.replace("First light", "Second wind"), encoding="utf-8", newline="\n")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    srv = uvicorn.Server(uvicorn.Config(server.app, log_level="error"))
    thread = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(.05)
    page = browser.new_page(viewport={"width": 1500, "height": 950})
    page.set_default_timeout(20_000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}/?song=songs/first.sm")
    expect(page.locator(".facts-bar b")).to_have_text("First light", timeout=20_000)
    yield page, tmp_path
    page.close()
    srv.should_exit = True
    thread.join(10)
    assert not errors, errors


def code(page, old, new):
    """Replace the score in the code pane, as a person pasting a changed copy would."""
    assert old in SONG
    page.locator(".cm-content").click()
    page.keyboard.press("Control+a")
    page.locator(".cm-content").evaluate(
        "(el, t) => { const d = new DataTransfer(); d.setData('text/plain', t);"
        " el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }",
        SONG.replace(old, new))


def render(page):
    page.locator(".render-btn").click()
    expect(page.locator(".status")).to_have_text(re.compile(r"^(rendered|remixed) "), timeout=60_000)
    return page.locator(".status").inner_text()


def test_a_song_opens_with_its_facts_and_arrangement(studio):
    page, _ = studio
    expect(page.locator(".facts-bar")).to_contain_text("120 bpm")
    expect(page.locator(".facts-bar")).to_contain_text("4/4")
    expect(page.locator(".check")).to_contain_text("checked")
    expect(page.locator(".cm-content")).to_contain_text("First light")


def test_render_plays_and_measures(studio):
    page, _ = studio
    assert render(page).startswith("rendered")
    page.get_by_role("button", name="QA", exact=True).click()
    expect(page.locator(".inspector")).to_contain_text("LUFS")
    page.locator(".dock-tabs button", has_text="Mixer").click()
    lufs = page.locator(".strip.master .master-num b").first
    expect(lufs).to_have_text(re.compile(r"^-\d+\.\d$"))
    expect(page.locator(".strip", has_text="bass").first.locator(".strip-foot")).to_contain_text(re.compile(r"-\d+\.\d"))


def test_an_edit_marks_the_audio_stale_and_a_render_clears_it(studio):
    page, _ = studio
    render(page)
    expect(page.locator(".pill.warn")).to_have_count(0)
    code(page, "dyn=mf", "dyn=p")
    expect(page.locator(".pill.warn")).to_contain_text("out of date")
    render(page)
    expect(page.locator(".pill.warn")).to_have_count(0)


def test_errors_are_reported_and_recoverable(studio):
    page, _ = studio
    code(page, "bass:roots dyn=mf", "bass:rootz dyn=mf")
    expect(page.locator(".check")).to_contain_text("error")
    page.locator(".check").click()
    expect(page.locator(".inspector")).to_contain_text("rootz")
    page.locator(".render-btn").click()
    expect(page.locator(".status")).to_contain_text("can't render")
    page.locator(".cm-content").click()
    page.keyboard.press("Control+z")
    expect(page.locator(".check")).to_contain_text("checked")


def test_save_writes_the_file_and_open_switches_songs(studio):
    page, root = studio
    code(page, "First light", "First dawn")
    expect(page.locator(".facts-bar b")).to_have_text("First dawn")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator("header .dot")).to_have_count(0)
    assert "First dawn" in (root / "songs" / "first.sm").read_text(encoding="utf-8")
    page.locator(".files").get_by_text("second", exact=False).first.click()
    expect(page.locator(".facts-bar b")).to_have_text("Second wind")


@pytest.mark.parametrize("tab", ["Conductor", "AI Lab", "Harmony Library", "Piano roll", "Instruments", "Mixer", "Video", "Code"])
def test_every_pane_opens(studio, tab):
    page, _ = studio
    page.locator(".dock-tabs button", has_text=tab).click()
    expect(page.locator(".dock-tabs button.on")).to_contain_text(tab)
    expect(page.locator(".dock-body > *:visible").first).to_be_visible()
    page.wait_for_timeout(400)                                      # let the pane's requests land (errors fail the test)


def test_new_song_opens_the_template_dialog(studio):
    page, _ = studio
    page.locator("header").get_by_role("button", name="New", exact=True).click()
    expect(page.get_by_text("Pop song", exact=False).first).to_be_visible()


def test_mute_remixes_instead_of_rendering(studio):
    page, _ = studio
    render(page)
    page.locator(".dock-tabs button", has_text="Mixer").click()
    page.locator(".strip", has_text="bass").first.locator("button.m").click()
    page.locator(".render-btn").click()
    expect(page.locator(".status")).to_have_text(re.compile(r"^remixed "), timeout=30_000)
