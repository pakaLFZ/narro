"""Comments taken out of narro: what each file holds, read back as another program would."""
import csv
import json
import re
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

import pytest

from narro import comments
from narro.store import Refused, Studio, now, write_json


@pytest.fixture
def desk_with_comments(desk):
    settings, studio, url, narro, wait = desk
    studio.create("clip", "Ça & là")
    folder = studio.version_folder("clip", 1)
    folder.mkdir(parents=True)
    version = {
        "v": 1,
        "summary": "First",
        "draft": False,
        "created": now(),
        "width": 1920,
        "height": 1080,
        "fps": 30.0,
        "frames": 9000,
        "duration": 300,
        "scenes": [{"name": "Start", "start": 0, "duration": 2}, {"name": "Rest", "start": 2, "duration": 298}],
    }
    write_json(folder / "version.json", version)
    ids = []
    for index, (frame, end, text) in enumerate([(3675, 3735, "Slower | here\nplease, 慢一点"), (0, None, "=SUM(A1)"), (None, None, "- all of it is <too> loud")]):
        ids.append(f"{index}" * 32)
        op = {
            "kind": "note",
            "id": ids[-1],
            "v": 1,
            "frame": frame,
            "end": end,
            "text": text,
        }
        studio.apply("clip", op)
    studio.apply("clip", {"kind": "status", "note": ids[1], "status": "done"})
    narro("reply", "clip", ids[0], "Done at half speed")
    return settings, studio, url, narro


def test_the_table_opens_in_a_spreadsheet(desk_with_comments):
    settings, studio, url, narro = desk_with_comments
    said = narro("comments", "clip")
    path = Path(re.search(r"\S+\.csv", said)[0])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, newline="", encoding="utf-8-sig") as file:
        whole, first, later = csv.DictReader(file)
    assert (whole["From"], whole["Comment"]) == ("", "'- all of it is <too> loud")
    assert (first["From"], first["Status"], first["Comment"], first["Scene"]) == ("00:00:00:00", "done", "'=SUM(A1)", "Start")
    assert (later["From"], later["To"], later["First frame"], later["End frame"]) == ("00:02:02:15", "00:02:04:15", "3675", "3735")
    assert (later["Comment"], later["Answers"], later["Scene"]) == ("Slower | here\nplease, 慢一点", "agent: Done at half speed", "Rest")


def test_resolve_gets_an_event_and_a_marker_line_for_each_comment(desk_with_comments):
    settings, studio, url, narro = desk_with_comments
    made = comments.export(settings, studio, "clip")
    lines = Path(made["files"][1]).read_text().splitlines()
    assert lines[:3] == ["TITLE: Ça & là, version 1", "FCM: NON-DROP FRAME", ""]
    assert lines[9] == "003  001      V     C        01:02:02:15 01:02:02:16 01:02:02:15 01:02:02:16"
    assert lines[10] == " |C:ResolveColorBlue |M:person: Slower / here please, 慢一点 agent: Done at half speed |D:60"
    assert lines[7] == " |C:ResolveColorGreen |M:person: =SUM(A1) |D:1"
    assert lines[4].startswith(" |C:ResolveColorBlue |M:Whole video, person: - all")


def test_premiere_gets_a_sequence_with_a_marker_for_each_comment(desk_with_comments):
    settings, studio, url, narro = desk_with_comments
    request = urllib.request.Request(f"{url}api/v/clip/comments", data=json.dumps({"v": 1}).encode())
    made = json.loads(urllib.request.urlopen(request).read())
    sequence = ElementTree.parse(made["files"][2]).getroot().find("sequence")
    found = []
    for marker in sequence.findall("marker"):
        found.append((marker.findtext("in"), marker.findtext("out"), marker.findtext("name")))
    assert found == [("0", "-1", "1, open, whole video"), ("0", "-1", "2, done"), ("3675", "3735", "3, open")]
    assert sequence.findall("marker")[2].findtext("comment") == "person: Slower | here please, 慢一点\nagent: Done at half speed"
    assert (sequence.findtext("duration"), sequence.findtext("rate/timebase"), sequence.findtext("rate/ntsc")) == ("9000", "30", "FALSE")
    assert sequence.findtext("media/video/format/samplecharacteristics/width") == "1920"


def test_a_version_without_comments_says_where_there_are_some(desk_with_comments):
    settings, studio, url, narro = desk_with_comments
    version = json.loads((studio.version_folder("clip", 1) / "version.json").read_text())
    studio.version_folder("clip", 2).mkdir()
    write_json(studio.version_folder("clip", 2) / "version.json", version | {"v": 2})
    with pytest.raises(Refused, match="Version 2 has no comments. There are some on version 1."):
        comments.export(settings, studio, "clip")


def test_a_poster_gets_the_table_with_its_pages(tmp_path):
    studio = Studio(tmp_path / "studio")
    studio.start("sheet", "Sheet", "a4", "poster")
    op = {
        "kind": "note",
        "id": "a" * 32,
        "v": 0,
        "frame": 15,
        "text": "Larger title",
    }
    studio.apply("sheet", op)
    made = comments.export({}, studio, "sheet")
    assert len(made["files"]) == 1
    with open(made["files"][0], newline="", encoding="utf-8-sig") as file:
        [row] = csv.DictReader(file)
    assert (row["From"], row["Comment"]) == ("page 1", "Larger title")
