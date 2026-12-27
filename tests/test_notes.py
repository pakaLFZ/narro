"""The person's words always reach the agent, whatever is wrong with the film or its pictures, and are asked for again until they have."""
import shutil

import pytest
from playwright.sync_api import expect, sync_playwright

from narro import cli
from narro import render as engine
from narro.store import Refused, Studio, now, write_json
from test_edit import drag, on_frame, open_film

FIRST, SECOND, THIRD = "a" * 32, "b" * 32, "c" * 32


def write(studio, note, text, **more):
    op = {
        "kind": "note",
        "id": note,
        "v": 0,
        "frame": 30,
        "text": text,
    }
    studio.apply("clip", op | more)
    studio.apply("clip", {"kind": "send"})


@pytest.fixture
def studio(tmp_path):
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "square")
    return studio


@pytest.fixture
def no_picture(monkeypatch):
    def fail(*_):
        raise RuntimeError("the browser went away")
    monkeypatch.setattr(engine, "glimpse", fail)


def test_a_broken_film_does_not_keep_the_words_back(desk):
    _, studio, _, narro, _ = desk
    studio.start("clip", "Clip", "square")
    folder = studio.version_folder("clip", 1)
    folder.mkdir(parents=True)
    version = {
        "v": 1,
        "created": now(),
        "fps": 30,
        "frames": 300,
        "scenes": [],
    }
    write_json(folder / "version.json", version)
    write(studio, FIRST, "Slower here", layer="hook", place="top left")
    write(studio, SECOND, "Louder at the end", v=1)
    write(studio, THIRD, "Calmer, all of it", frame=None)
    narro("reply", "clip", FIRST[:8], "How slow?")
    studio.apply("clip", {"kind": "reply", "id": "d" * 32, "note": FIRST, "text": "Half the speed"})
    studio.apply("clip", {"kind": "send"})
    shutil.rmtree(folder)
    (studio.folder("clip") / "script" / "film.json").write_text('{"kind": "video",')
    for words in (["notes", "clip"], ["notes", "clip", "--context"]):
        said = narro(*words)
        for part in ("Slower here", "layer: hook", "at frame 30", "place: top left", "person: Half the speed", "Louder at the end", "Calmer, all of it", "no picture of it: film.json is not JSON", "no picture of it: clip has no version yet"):
            assert part in said
    assert not studio.unread("clip")


def test_a_failed_picture_is_told_in_its_place_once_in_full(studio, no_picture, capsys):
    write(studio, FIRST, "Slower here", files=[studio.keep_attachment("clip", "a.png", b"1")["file"]])
    write(studio, SECOND, "Louder here")
    shutil.rmtree(studio.folder("clip") / "attached")
    cli.print_notes({}, studio, "clip", False)
    said = capsys.readouterr().out
    assert said.count("no picture of it: the browser went away") == 1 and "no picture of it: the same reason as above" in said
    assert "at 0:01.00 (frame 30)" in said and "attached, but the file is gone: a.png" in said
    assert "Slower here" in said and "Louder here" in said and not studio.unread("clip")


def test_a_note_sent_while_the_list_is_printed_stays_unread(studio, monkeypatch, capsys):
    def meanwhile(*_):
        if len(studio.read_talk("clip")["notes"]) == 1:
            write(studio, SECOND, "One more thing")
        raise RuntimeError("the browser went away")
    monkeypatch.setattr(engine, "glimpse", meanwhile)
    write(studio, FIRST, "Slower here")
    cli.print_notes({}, studio, "clip", False)
    assert "One more thing" not in capsys.readouterr().out and studio.unread("clip")
    cli.print_notes({}, studio, "clip", False)
    assert "One more thing" in capsys.readouterr().out and not studio.unread("clip")


def test_a_list_that_was_cut_off_is_asked_for_again(studio, monkeypatch):
    def stopped(*_):
        raise KeyboardInterrupt
    monkeypatch.setattr(engine, "glimpse", stopped)
    write(studio, FIRST, "Slower here")
    with pytest.raises(KeyboardInterrupt):
        cli.print_notes({}, studio, "clip", False)
    assert studio.unread("clip")


def test_a_comment_made_on_the_page_while_the_film_is_broken_reaches_the_agent(desk):
    settings, studio, url, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    path = studio.folder("clip") / "script" / "film.json"
    whole = path.read_text()
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        path.write_text(whole[:200])
        page.wait_for_timeout(900)
        page.keyboard.press("b")
        drag(page, on_frame(page, 200, 500), on_frame(page, 800, 900))
        page.keyboard.type("Make this bigger")
        page.keyboard.press("Enter")
        page.wait_for_function("!Object.keys(localStorage).some((key) => key.startsWith('narro.outbox.') && JSON.parse(localStorage[key]).length)")
        expect(page.get_by_text("Make this bigger").first).to_be_visible()
        browser.close()
    [note] = studio.read_talk("clip")["notes"]
    assert (note["v"], note["frame"], note["sent"], note["sources"]) == (0, 0, True, [])
    assert note["drawing"][0]["type"] == "box" and note["place"]
    assert studio.unread("clip")
    said = narro("notes", "clip")
    assert "Make this bigger" in said and "at frame 0" in said and "no picture of it: film.json is not JSON" in said
    path.write_text(whole)
    assert "frame with their drawing: " in narro("notes", "clip")


def test_only_a_broken_film_is_passed_over(studio):
    path = studio.folder("clip") / "script" / "film.json"
    path.write_bytes(b"\xff\xfe")
    write(studio, FIRST, "Slower here", layer="hook", frame=90, end=120)
    [note] = studio.read_talk("clip")["notes"]
    assert (note["frame"], note["end"], note["layer"], note["sources"]) == (90, 120, "hook", [])
    with pytest.raises(Refused, match="no version"):
        write(studio, SECOND, "Louder", v=3)
    path.unlink()
    with pytest.raises(Refused, match="no version"):
        write(studio, THIRD, "Calmer")
