"""The bank of other people's videos: what goes in is found again, counts are kept over time, and a bad file changes nothing."""
import json

import pytest

from narro import bank
from narro.store import Refused

SPIN = "https://x.com/lab/status/1"
CHAT = "https://x.com/maker/status/2"


@pytest.fixture
def kept(tmp_path):
    posts = [
        {
            "url": SPIN,
            "tool": "Proteins",
            "handle": "@lab",
            "field": "science",
            "shows": "One structure turning",
            "views": "1.4m",
            "read_on": "2026-12-20",
        },
        {
            "url": CHAT,
            "tool": "Helper",
            "handle": "@maker",
            "field": "agent workflow",
            "shows": "A prompt becomes a page",
            "views": "93.3k",
            "views_exact": 93312,
            "read_on": "2026-12-20",
        },
    ]
    notes = [
        {
            "url": SPIN,
            "seconds": 19,
            "hook": {
                "until": 2,
                "picture": "a ribbon fills the frame",
                "words": "",
            },
            "shots": [],
            "elements": ["3d-turn", "logo-ending"],
        },
    ]
    (tmp_path / "posts.json").write_text(json.dumps(posts))
    (tmp_path / "notes.jsonl").write_text("\n".join(map(json.dumps, notes)))
    opened = bank.open_bank(tmp_path)
    assert bank.add(opened, tmp_path / "posts.json") == {"post": 2}
    assert bank.add(opened, tmp_path / "notes.jsonl") == {"note": 1}
    return opened


def links(posts):
    found = []
    for post in posts:
        found.append(post["url"])
    return found


def test_search_reads_posts_and_notes(kept):
    assert links(bank.find(kept)) == [SPIN, CHAT]
    assert links(bank.find(kept, "ribbon")) == [SPIN]
    assert links(bank.find(kept, "structures turn")) == [SPIN]
    assert links(bank.find(kept, field="agent workflow")) == [CHAT]
    assert links(bank.find(kept, elements=["3d-turn"])) == [SPIN]
    assert links(bank.find(kept, least=bank.number("100k"))) == [SPIN]
    assert bank.find(kept, "\"quote (") == []


def test_counts_are_kept_over_time(kept):
    with kept:
        bank.keep(kept, {"url": CHAT, "read_at": "2026-12-26T10:00", "views": "101,204"})
    assert bank.one(kept, "@maker")["views"] == 101204
    assert kept.execute("select count(*) from readings where url = ?", (CHAT,)).fetchone()[0] == 2
    assert kept.execute("select views from readings where url = ? order by read_at", (CHAT,)).fetchone()[0] == 93312


def test_a_bad_file_changes_nothing(kept, tmp_path):
    (tmp_path / "bad.jsonl").write_text(json.dumps({"url": "https://x.com/new/status/3", "tool": "New"}) + "\n" + json.dumps({"tool": "No link"}))
    with pytest.raises(Refused, match="needs the \"url\""):
        bank.add(kept, tmp_path / "bad.jsonl")
    assert len(bank.find(kept)) == 2


def test_patterns_count_only_watched_videos(kept):
    assert ("3d-turn", 1, 1, 1_400_000) in bank.patterns(kept)


def test_numbers_as_x_shows_them():
    assert [bank.number(each) for each in ("2.3m", "17.4K", "1,204", 594, None, "many")] == [2_300_000, 17_400, 1204, 594, None, None]
