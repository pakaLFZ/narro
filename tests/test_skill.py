"""`narro skill`: the agent guide the command prints, the one text of skills/narro/SKILL.md."""
import os
import re
import subprocess
import sys
from pathlib import Path

from narro import skill
from narro.cli import parser

SOURCE = Path(__file__).parents[1] / "skills" / "narro" / "SKILL.md"
COMMANDS = ("taste", "taste add", "taste drop", "new NAME", "list", "check NAME", "look NAME", "open NAME", "wait NAME", "notes NAME", "notes NAME --context", "reply NAME", "ask NAME", "render NAME", "export NAME",
            "media add", "media list", "media use", "media path", "add NAME", "trace NAME", "find", "clip NAME", "scene NAME", "demo NAME", "record NAME", "music NAME", "voice NAME", "voices", "beats NAME",
            "study VIDEO", "frames VIDEO", "review VIDEO", "compare A B", "template save", "template list", "bank find", "bank patterns", "bank show", "bank add", "bank due", "bank read",
            "style list", "style show", "style save", "style drop")


def run(*words):
    return subprocess.run([sys.executable, "-m", "narro.cli", *words], env=os.environ | {"NARRO_CONFIG": "/no/config.json"}, capture_output=True, text=True, timeout=60)


def test_the_package_carries_the_skill_file_itself():
    assert skill.GUIDE.read_bytes() == SOURCE.read_bytes(), "cp skills/narro/SKILL.md src/narro/skill.md"
    assert SOURCE.read_text(encoding="utf-8").isascii()


def test_the_start_is_short_and_names_every_topic():
    start, everything = skill.text(), skill.text("all")
    topics = re.findall(r"^## ([a-z-]+): ", everything, re.MULTILINE)
    assert start.startswith("# narro\n") and len(start.encode()) <= 8192
    assert re.findall(r"^\| `([a-z-]+)` \|", start, re.MULTILINE) == topics and len(topics) > 5
    assert set(skill.TOPIC_OF.values()) <= set(topics)
    for topic in topics:
        assert skill.text(topic).startswith(f"## {topic}: ") and skill.text(topic).strip() in everything
    pointed = re.findall(r"`narro skill ([a-z-]+)`", everything)
    assert set(pointed) <= {*topics, "all"}


def test_all_holds_every_command_and_only_real_ones():
    everything = skill.text("all")
    assert [each for each in COMMANDS if f"narro {each}" not in everything] == []
    verbs = next(action.choices for action in parser()._actions if action.dest == "verb")
    assert set(re.findall(r"`narro ([a-z]+)", everything)) <= set(verbs)


def test_it_needs_no_config():
    assert run("skill").stdout == skill.text()
    assert run("skill", "music").stdout == skill.text("music")
    refused = run("skill", "nope")
    assert refused.returncode == 1 and "media, data, film" in refused.stderr
    assert skill.FIRST in run("--help").stdout.splitlines()[:2]
    assert skill.FIRST in run().stderr.splitlines()[:2]
    assert run("music", "--help").stdout.startswith("usage: narro music ")


def test_a_refusal_ends_with_its_topic(desk):
    _, _, _, narro, _ = desk
    try:
        narro("beats", "nowhere")
    except subprocess.CalledProcessError as refused:
        assert refused.stderr.endswith("\nGuide: narro skill music\n")
    else:
        raise AssertionError("a film that is not there has no beats")
