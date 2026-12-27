"""The agent guide in skill.md, a copy of skills/narro/SKILL.md that travels with the package: the part before its first `## <topic>: <title>` heading is the start, and each such heading begins a topic."""
import re
from pathlib import Path

from .store import Refused

FIRST = 'Agents: run "narro skill" first'
GUIDE = Path(__file__).with_name("skill.md")
TOPIC_OF = {
    "media": "media",
    "add": "data",
    "trace": "data",
    "find": "data",
    "check": "film",
    "clip": "film",
    "scene": "film",
    "look": "film",
    "render": "film",
    "demo": "demos",
    "record": "demos",
    "music": "music",
    "beats": "music",
    "voice": "music",
    "study": "study",
    "review": "study",
    "frames": "study",
    "compare": "study",
    "template": "study",
    "bank": "bank",
    "style": "style",
    "taste": "taste",
}


def text(asked=None) -> str:
    """What `narro skill [topic | all]` prints."""
    guide = re.sub(r"\A---\n.*?\n---\n+", "", GUIDE.read_text(encoding="utf-8"), flags=re.DOTALL)
    if asked == "all":
        return guide
    start, *topics = re.split(r"^(?=## [a-z-]+: )", guide, flags=re.MULTILINE)
    if not asked:
        return start.rstrip() + "\n"
    names = []
    for topic in topics:
        name = topic[3:topic.index(":")]
        if name == asked:
            return topic.rstrip() + "\n"
        names.append(name)
    raise Refused(f"The skill has no topic {asked}. Its topics: {', '.join(names)}, or all.")


def pointer(verb: str) -> str:
    """The line under a refusal that names the topic explaining `narro VERB`; empty when none does."""
    topic = TOPIC_OF.get(verb)
    return f"\nGuide: narro skill {topic}" if topic else ""
