"""What made each picture goes where the film goes, and is found by a number in it."""
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from narro import find, media, trace
from narro import render as engine
from narro.store import Refused, Studio
from narro.system import quoted

DRAW = """import csv, sys
from PIL import Image
rows = list(csv.DictReader(open(sys.argv[1])))
Image.new("RGB", (300, 200), (int(abs(float(rows[0]["energy"])) * 100), 90, 200)).save(sys.argv[2])
"""


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    """A folder of work with a script, its table and the picture it drew."""
    work = tmp_path / "work"
    (work / "data").mkdir(parents=True)
    (work / "chart.py").write_text(DRAW)
    (work / "data" / "energies.csv").write_text("site,molecule,energy\nB2,C2H6,-0.67412\nB6,CO2,-0.398\n")
    monkeypatch.chdir(work)
    draw(work)
    return work


def draw(work):
    subprocess.run([sys.executable, "chart.py", "data/energies.csv", "chart.png"], cwd=work, check=True)


def show(studio, slug, src="media/chart.png", layer="chart"):
    edit = {
        "do": "add",
        "at": 0,
        "layer": {
            "id": layer,
            "type": "image",
            "start": 3,
            "end": 5,
            "src": src,
        },
    }
    studio.edit(slug, [edit])


def with_chart(studio, work, slug="clip"):
    studio.start(slug, "Clip", "square")
    path, record = media.take(studio, slug, work / "chart.png", script="chart.py", data=["data/energies.csv"], command="python chart.py data/energies.csv chart.png", title="Binding energy")
    show(studio, slug)
    return path, record


def entry_of(studio, slug, layer="chart"):
    [entry] = [each for each in trace.entries(studio, slug) if each["layer"] == layer]
    return entry


def test_a_chart_is_added_traced_and_found_with_one_command_each(desk, desktop):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip", "--shape", "square")
    said = narro("add", "clip", "chart.png", "--script", "chart.py", "--data", "data/energies.csv", "--command", "python chart.py data/energies.csv chart.png")
    assert said.splitlines()[0] == "media/chart.png"
    show(studio, "clip")
    [entry] = json.loads(narro("trace", "clip", "chart", "--json"))
    source = entry["record"]["source"]
    assert (source["script"], source["sha256"]) == ("chart.py", trace.digest_of(desktop / "chart.py"))
    assert source["inputs"] == [{"file": "energies.csv", "sha256": trace.digest_of(desktop / "data" / "energies.csv")}]
    assert (entry["traced"], entry["changed"], entry["start"], entry["end"]) == (True, [], 3, 5)
    assert entry["again"] == f"cd {quoted(desktop.as_posix())} && python chart.py data/energies.csv chart.png"
    [hit] = json.loads(narro("find", "0.674", "--json"))["found"]
    assert (hit["video"], hit["kind"], hit["start"], hit["layers"][0]["id"]) == ("clip", "data", 3, "chart")
    assert (hit["where"], hit["text"], hit["rounded"]) == ("media/chart.png < energies.csv:2", "site=B2, molecule=C2H6, energy=-0.67412", True)
    assert "note" not in narro("check", "clip")


def test_nothing_in_the_film_tells_whose_computer_it_was(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "square")
    home = Path.home()
    command = f"TOKEN=abc123 {home}/venv/bin/python {desktop}/chart.py --in={desktop}/data/energies.csv > '{home}/my notes/log.txt'; scp chart.png {home.name}@box:{home}/x/chart.png"
    media.take(studio, "clip", desktop / "chart.png", script=desktop / "chart.py", data=[desktop / "data/energies.csv"], command=command)
    record = (studio.root / "clip/script/made-from/media/chart.png/record.json").read_text()
    for private in (str(home), home.name, str(tmp_path), "abc123"):
        assert private not in record
    assert json.loads(record)["command"].startswith("TOKEN=HIDDEN python chart.py --in=data/energies.csv > log.txt")
    for path in (r"C:\Users\Someone\work\chart.py", "C:/Users/Someone/work/chart.py", r"\\server\Someone\chart.py", r"--in=C:\Users\Someone\chart.py"):
        assert trace.travelling(f"python {path} a.csv", desktop, {}) == f"python {'--in=' if '--in' in path else ''}chart.py a.csv"
    assert trace.travelling(f"python '{home / 'x.py'}' {home.as_posix()}/data", desktop, {}) == "python x.py data"
    assert trace.clean_address("https://me:pw@a.org/b.png?size=2&X-Amz-Signature=9&api_key=1") == "https://a.org/b.png?size=2"


def test_what_changed_since_is_said_by_name(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    path, _ = with_chart(studio, desktop)
    table = desktop / "data" / "energies.csv"
    table.write_text(table.read_text().replace("0.398", "0.399"))
    assert entry_of(studio, "clip")["changed"] == [{"file": "energies.csv", "says": "has changed since"}]
    assert "note: chart: energies.csv has changed since" in trace.notes("clip", trace.entries(studio, "clip"))
    draw(desktop)
    media.take(studio, "clip", desktop / "chart.png", script="chart.py", data=[table])
    assert entry_of(studio, "clip")["changed"] == []
    assert [each.name for each in path.parent.glob("*.png")] == ["chart.png"]
    Image.new("RGB", (30, 20)).save(path)
    (trace.place_of(path) / "chart.py").write_text("another")
    assert [each["file"] for each in entry_of(studio, "clip")["changed"]] == ["chart.png", "chart.py"]


def test_a_film_moved_to_another_computer_makes_its_chart_again(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    with_chart(studio, desktop)
    other = Studio(tmp_path / "elsewhere")
    shutil.move(studio.folder("clip"), other.root / "clip")
    os.chdir(tmp_path)
    shutil.rmtree(desktop)
    entry = entry_of(other, "clip")
    assert entry["traced"] and entry["changed"] == []
    drawn = trace.digest_of(other.root / "clip/script/media/chart.png")
    line = entry["again"].replace("&& python ", f"&& {sys.executable} ")
    subprocess.run(line, shell=True, check=True)
    assert trace.digest_of(Path(entry["folder"]) / "chart.png") == drawn
    assert find.look(other, ["B2", "0.67412"])[0]["layers"][0]["id"] == "chart"


def test_large_raw_data_stays_where_it_is(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "square")
    raw = desktop / "raw.npz"
    raw.write_bytes(b"\0" * (trace.LARGEST_KEPT + 1))
    path, record = media.take(studio, "clip", desktop / "chart.png", script="chart.py", data=["data/energies.csv", "raw.npz"])
    assert record["outside"] == {"raw.npz": trace.LARGEST_KEPT + 1}
    assert record["source"]["inputs"][1] == {"file": "raw.npz", "sha256": trace.digest_of(raw)}
    assert sorted(each.name for each in trace.place_of(path).rglob("*") if each.is_file()) == ["chart.py", "energies.csv", "record.json"]
    assert trace.origins(studio)[record["id"]]["files"]["raw.npz"]["path"] == str(raw)
    show(studio, "clip")
    raw.write_bytes(b"\1" * (trace.LARGEST_KEPT + 1))
    assert entry_of(studio, "clip")["changed"] == [{"file": "raw.npz", "says": "has changed since"}]
    with pytest.raises(Refused, match="is a folder"):
        media.take(studio, "clip", desktop / "chart.png", script="chart.py", data=["data"])
    assert trace.read(trace.place_of(path)) == record


def test_a_film_from_before_works_and_counts_as_untraced(desk):
    _, studio, _, narro, _ = desk
    studio.start("old", "Old", "square")
    Image.new("RGB", (30, 20)).save(studio.folder("old") / "script" / "media" / "chart.png")
    show(studio, "old")
    said = narro("check", "old")
    assert "note: nothing says what made media/chart.png." in said
    assert "untraced: nothing says what made it" in narro("trace", "old")
    assert not (studio.folder("old") / "script" / "made-from").exists()
    assert "media/chart.png, untraced" in narro("notes", "old", "--context")
    assert "old  3.00 to 5.00 s  chart (image)" in narro("find", "chart")


@pytest.mark.parametrize("asked, text, met", [
    ("0.674", "0.674 eV", 0),
    ("0.674", "\u22120.6741", 1),
    ("-0.674", "0.674", None),
    ("0.674", "10.674", None),
    ("0.674", "0.6749", None),
    ("6", "C2H6 at 300 K", None),
    ("1234", "1,234 papers", 0),
    ("1e-3", "p = 0.001", 0),
    ("300", "300.4", None),
    ("12%", "12 % more", 0),
    ("binding c2h6", "Binding of C2H6", 0),
    ("binding co2", "Binding of C2H6", None),
])
def test_a_number_is_met_as_a_number(asked, text, met):
    assert find.Question([asked]).met(text) == met


def test_search_goes_over_all_films_and_says_when(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    with_chart(studio, desktop, "one")
    with_chart(studio, desktop, "two")
    assert [each["video"] for each in find.look(studio, ["energies.csv"])] == ["one", "two"]
    assert [each["video"] for each in find.look(studio, ["0.398"], "two")] == ["two"]
    [script] = find.look(studio, ["DictReader"], "one")
    named, *_ = find.look(studio, ["binding", "energy"], "one")
    assert (named["kind"], named["text"]) == ("title", "Binding energy")
    assert (script["kind"], script["where"]) == ("script", "media/chart.png < chart.py:3")
    captions = {
        "id": "said",
        "type": "captions",
        "start": 2,
        "end": 6,
        "lines": [{"start": 0, "end": 1, "text": "Nothing"}, {"start": 1.5, "end": 3, "text": "It binds at 0.67"}],
    }
    studio.edit("one", [{"do": "add", "at": 0, "layer": captions}])
    first, second = find.look(studio, ["0.67"], "one")
    assert (first["kind"], first["start"], first["end"]) == ("layer", 3.5, 5) and second["rounded"]
    with pytest.raises(Refused, match="Say what to look for"):
        find.look(studio, [" "])


def test_a_comment_on_a_layer_brings_what_made_it(desk, desktop):
    _, studio, url, narro, _ = desk
    with_chart(studio, desktop)
    note = {
        "kind": "note",
        "id": "a" * 32,
        "v": 0,
        "frame": 100,
        "text": "Is 0.674 in eV?",
        "layer": "chart",
    }
    studio.apply("clip", note)
    studio.apply("clip", note | {"id": "b" * 32, "text": "Too crowded", "layer": None})
    studio.apply("clip", {"kind": "send"})
    said = narro("notes", "clip")
    assert "made by chart.py" in said and "energies.csv" in said and "again: cd " in said
    assert "shown then: chart, media/chart.png, made by chart.py" in said
    [kept] = studio.read_talk("clip")["notes"][0]["sources"]
    assert kept["source"]["script"] == "chart.py"
    (desktop / "chart.py").write_text(DRAW + "# in eV\n")
    media.take(studio, "clip", desktop / "chart.png", script="chart.py", data=["data/energies.csv"])
    assert f"when they wrote this it was made by chart.py ({kept['source']['sha256'][:12]})" in narro("notes", "clip")


def test_an_agent_that_joins_gets_the_film_in_one_answer(desk, desktop):
    _, studio, _, narro, _ = desk
    with_chart(studio, desktop)
    narro("ask", "clip", "Which site first?", "--at", "1")
    [note] = studio.read_talk("clip")["notes"]
    narro("reply", "clip", note["id"][:8], "B2")
    studio.apply("clip", {"kind": "status", "note": note["id"], "status": "done"})
    studio.apply("clip", {"kind": "note", "id": "c" * 32, "v": 0, "frame": None, "text": "Make it calmer"})
    studio.apply("clip", {"kind": "send"})
    said = narro("notes", "clip", "--context")
    for part in ("Clip (clip): video, 1080x1080", "image chart", "made by chart.py", "energies.csv (site, molecule, energy; 2 rows)", "done: Which site first? -> B2", "Make it calmer"):
        assert part in said
    assert said.index("energies.csv") < said.index("Which site first?") < said.index("Make it calmer")


def test_a_layer_that_draws_itself_has_a_record_too(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "square")
    bars = {
        "id": "bars",
        "type": "html",
        "start": 1,
        "end": 2,
        "html": "<b>-0.674 eV</b>",
    }
    studio.edit("clip", [{"do": "add", "at": 0, "layer": bars}])
    layer = studio.film("clip")["layers"][0]
    trace.keep(studio, trace.place_of_layer(studio.folder("clip") / "script", "bars"), "data", layer=layer, data=["data/energies.csv"])
    studio.edit("clip", [{"do": "layer", "id": "bars", "set": {"start": 1.5}}])
    assert entry_of(studio, "clip", "bars")["changed"] == []
    studio.edit("clip", [{"do": "layer", "id": "bars", "set": {"html": "<b>-0.7 eV</b>"}}])
    assert entry_of(studio, "clip", "bars")["changed"][0]["file"] == "bars"


def test_the_record_goes_with_the_file_through_the_library(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    path, record = with_chart(studio, desktop)
    kept = media.add(studio, path, "launch")
    kept = media.rename(studio, kept.relative_to(studio.root).as_posix(), "energies")
    kept = media.move(studio, kept.relative_to(studio.root).as_posix(), "done")
    assert [each["name"] for each in media.everything(studio)["files"] if each["place"] == "library"] == ["energies.png"]
    assert media.everything(studio)["folders"] == ["done", "launch"]
    studio.start("next", "Next", "square")
    used = media.use(studio, "next", "media/done/energies.png")
    there = trace.read(trace.place_of(used))
    assert (there["file"], there["source"]) == ("energies.png", record["source"])
    assert (trace.place_of(used) / "data" / "energies.csv").is_file()
    media.drop(studio, "media/done/energies.png")
    assert not trace.place_of(kept).exists()


def test_a_folio_figure_brings_its_own_record(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "square")
    said = {
        "trace": 1,
        "kind": "figure-file",
        "file": "chart.png",
        "cwd": str(desktop),
        "source": {
            "script": str(desktop / "chart.py"),
            "command": "folio py chart.py data/energies.csv chart.png",
            "inputs": [{"path": str(desktop / "data" / "energies.csv"), "sha256": trace.digest_of(desktop / "data" / "energies.csv")}, {"path": "/raw/gone.npz", "sha256": "0" * 64}],
        },
    }
    (desktop / "chart.png.trace.json").write_text(json.dumps(said))
    path, record = media.take(studio, "clip", desktop / "chart.png")
    assert record["app"]["name"] == "folio" and record["command"] == "folio py chart.py data/energies.csv chart.png"
    assert [each["file"] for each in record["source"]["inputs"]] == ["energies.csv", "gone.npz"]
    assert str(tmp_path) not in (trace.place_of(path) / "record.json").read_text()


def test_a_file_the_person_drops_in_says_so(desk, desktop):
    _, studio, url, narro, _ = desk
    studio.start("clip", "Clip", "square")
    name = urllib.parse.quote("my 图.png")
    request = urllib.request.Request(f"{url}api/v/clip/media?name={name}", data=(desktop / "chart.png").read_bytes())
    made = json.loads(urllib.request.urlopen(request).read())
    show(studio, "clip", made["src"])
    assert "given by the person, as my 图.png" in narro("trace", "clip")
    assert "note" not in narro("check", "clip")


def test_a_version_keeps_what_made_its_own_pictures(desk, desktop):
    _, studio, _, narro, _ = desk
    with_chart(studio, desktop)
    studio.edit("clip", [{"do": "film", "set": {"duration": 4}}])
    narro("render", "clip", "--summary", "First", "--draft")
    first = trace.digest_of(desktop / "chart.py")
    (desktop / "chart.py").write_text(DRAW + "# again\n")
    media.take(studio, "clip", desktop / "chart.png", script="chart.py", data=["data/energies.csv"])
    [then] = json.loads(narro("trace", "clip@1", "chart", "--json"))
    assert then["record"]["source"]["sha256"] == first != entry_of(studio, "clip")["record"]["source"]["sha256"]


def test_a_clip_and_a_demo_say_what_they_were_made_from(desk, tmp_path):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    folder = tmp_path / "frames"
    folder.mkdir()
    for index in range(4):
        Image.new("RGB", (64, 64), (index * 60, 0, 0)).save(folder / f"{index}.png")
    narro("clip", "clip", str(folder), "--fps", "30", "--name", "walk")
    record = trace.read(trace.place_of(studio.folder("clip") / "script/media/walk.mp4"))
    assert (record["kind"], record["pictures"], record["command"]) == ("pictures", "4 pictures of frames", "narro clip {video} frames --fps 30 --name walk")
    page = tmp_path / "page.html"
    page.write_text("<button>New</button>")
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps([{"open": "page.html"}, {"click": "text=New"}]))
    narro("demo", "clip", str(steps), "--size", "640x400")
    narro("demo", "clip", str(steps), "--size", "640x400")
    [entry] = [each for each in trace.entries(studio, "clip") if each["type"] == "screen"]
    assert entry["traced"] and entry["record"]["opens"] == ["page.html"]
    assert [each["file"] for each in entry["record"]["source"]["inputs"]] == ["page.html"]
    assert entry["again"].endswith(f"narro demo clip {quoted(str(steps))} --size 640x400")
    assert len(list((studio.folder("clip") / "script/made-from/media").glob("demo-*"))) == 1


def test_an_exported_film_says_by_itself_what_it_was_made_from(desk, desktop, tmp_path):
    settings, studio, _, narro, _ = desk
    with_chart(studio, desktop)
    studio.edit("clip", [{"do": "film", "set": {"duration": 4}}])
    narro("render", "clip", "--summary", "First", "--draft")
    video = tmp_path / "posted.mp4"
    shutil.move(narro("export", "clip").splitlines()[-2], video)
    rendered = (studio.version_folder("clip", 1) / "video.mp4").read_bytes()
    assert video.read_bytes()[: len(rendered)] == rendered and video.stat().st_size > len(rendered)
    assert engine.probe(settings, video) == engine.probe(settings, studio.version_folder("clip", 1) / "video.mp4")
    decoded = subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-i", str(video), "-f", "null", "-"], capture_output=True, text=True)
    assert (decoded.returncode, decoded.stderr) == (0, "")
    shutil.rmtree(studio.folder("clip"))
    [entry] = json.loads(narro("trace", str(video), "chart", "--json"))
    assert entry["source"]["inputs"] == [{"file": "energies.csv", "sha256": trace.digest_of(desktop / "data" / "energies.csv")}]
    assert "made by chart.py" in narro("trace", str(video))
    said = json.dumps(trace.sealed(video))
    for private in (str(Path.home()), str(tmp_path), "python chart.py", "Binding energy", "-0.67412"):
        assert private not in said


def test_only_a_whole_mp4_with_a_record_is_written_to(tmp_path, desktop):
    studio = Studio(tmp_path / "studio")
    with_chart(studio, desktop)
    found = trace.entries(studio, "clip")
    video = tmp_path / "a.mp4"
    whole = b"\0\0\0\x08ftyp" + b"\0\0\0\x0cmdatabcd"
    video.write_bytes(whole)
    assert not trace.seal(video, []) and video.read_bytes() == whole and trace.sealed(video) is None
    assert trace.seal(video, found) and trace.sealed(video)["shown"][0]["layer"] == "chart"
    for broken in (b"", b"text", whole[:-1], b"\0\0\0\x08ftyp\0\0\0\0mdatabcd"):
        video.write_bytes(broken)
        assert not trace.seal(video, found) and video.read_bytes() == broken
