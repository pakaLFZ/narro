"""A searchable bank of other people's videos: what a post showed, how often it was seen on each day it was read, and notes on how its video is made. It keeps links and notes, never the videos."""
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .store import Refused, now

COUNTS = ("views", "likes", "reposts", "replies", "bookmarks")
FACTS = ("handle", "tool", "field", "style", "posted", "shows")
STALE_DAYS = 7
TABLES = """
create table if not exists posts (url text primary key, handle text, tool text, field text, style text, posted text, shows text);
create table if not exists readings (url text, read_at text, views integer, likes integer, reposts integer, replies integer, bookmarks integer, source text, primary key (url, read_at));
create table if not exists notes (url text primary key, note text);
create table if not exists elements (url text, element text, primary key (url, element));
create virtual table if not exists words using fts5(url unindexed, said, tokenize="porter unicode61");
"""


def open_bank(studio: Path) -> sqlite3.Connection:
    bank = sqlite3.connect(Path(studio) / "bank.sqlite")
    bank.row_factory = sqlite3.Row
    bank.executescript(TABLES)
    return bank


def number(value):
    """2.3m, 17.4K and 1,204 as whole numbers; None for what was not shown."""
    if value is None or isinstance(value, (int, float)):
        return None if value is None else round(value)
    found = re.fullmatch(r"([\d.]+)([kmb]?)", str(value).strip().lower().replace(",", ""))
    if not found:
        return None
    return round(float(found[1]) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[found[2]])


def said_in(value) -> str:
    """Every word in a note, whatever its shape."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        parts = []
        for each in value:
            parts.append(said_in(each))
        return " ".join(parts)
    return "" if value is None else str(value)


def index(bank, url: str) -> None:
    post = bank.execute("select * from posts where url = ?", (url,)).fetchone()
    note = bank.execute("select note from notes where url = ?", (url,)).fetchone()
    said = []
    if post:
        for fact in FACTS:
            said.append(post[fact] or "")
    if note:
        said.append(said_in(json.loads(note["note"])))
    bank.execute("delete from words where url = ?", (url,))
    bank.execute("insert into words values (?, ?)", (url, " ".join(said)))


def keep_reading(bank, entry: dict, read_at: str) -> None:
    values = [entry["url"], read_at]
    for count in COUNTS:
        values.append(number(entry.get(f"{count}_exact", entry.get(count))))
    values.append(entry.get("source") or entry.get("views_source"))
    bank.execute("insert or replace into readings values (?, ?, ?, ?, ?, ?, ?, ?)", values)


def keep(bank, entry: dict) -> str:
    """A post, a reading of its counts, or a note on its video: which one it is shows from its keys."""
    url = entry.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise Refused(f"An entry needs the \"url\" of its post, starting with https://: {json.dumps(entry)[:120]}")
    if "read_at" in entry:
        keep_reading(bank, entry, entry["read_at"])
        return "reading"
    if "hook" in entry or "shots" in entry:
        bank.execute("insert or replace into notes values (?, ?)", (url, json.dumps(entry, ensure_ascii=False)))
        bank.execute("delete from elements where url = ?", (url,))
        for element in entry.get("elements", []):
            bank.execute("insert or ignore into elements values (?, ?)", (url, element))
        index(bank, url)
        return "note"
    if not entry.get("tool"):
        raise Refused(f"{url} needs a \"tool\" for a post, \"read_at\" for a reading, or \"hook\" and \"shots\" for a note.")
    values = [url]
    for fact in FACTS:
        values.append(entry.get(fact))
    bank.execute("insert or replace into posts (url, handle, tool, field, style, posted, shows) values (?, ?, ?, ?, ?, ?, ?)", values)
    if entry.get("read_on") and entry.get("views") is not None:
        keep_reading(bank, entry, entry["read_on"])
    index(bank, url)
    return "post"


def entries(path: Path) -> list:
    """A JSON list, or one JSON object a line."""
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        return json.loads(text)
    found = []
    for line in text.splitlines():
        if line.strip():
            found.append(json.loads(line))
    return found


def add(bank, path: Path) -> dict:
    """All of a file, or nothing of it."""
    kept = {}
    with bank:
        for entry in entries(path):
            kind = keep(bank, entry)
            kept[kind] = kept.get(kind, 0) + 1
    return kept


NEWEST = """select p.*, r.views, r.likes, r.read_at, n.note is not null as watched from posts p
left join readings r on r.url = p.url and r.read_at = (select max(read_at) from readings where url = p.url and views is not null)
left join notes n on n.url = p.url"""


def find(bank, words="", field=None, elements=(), least=0, limit=20) -> list:
    """The posts that have every word and element, the most seen first."""
    where = ["coalesce(r.views, 0) >= ?"]
    values = [least]
    if words:
        asked = []
        for word in re.findall(r"\w+", words):
            asked.append(f'"{word}"*')
        where.append("p.url in (select url from words where words match ?)")
        values.append(" ".join(asked))
    if field:
        where.append("p.field = ?")
        values.append(field)
    for element in elements:
        where.append("p.url in (select url from elements where element = ?)")
        values.append(element)
    return bank.execute(f"{NEWEST} where {' and '.join(where)} order by r.views desc limit ?", [*values, limit]).fetchall()


def one(bank, asked: str):
    """A post by its link, its maker or its tool."""
    found = bank.execute(f"{NEWEST} where p.url = ? or lower(p.handle) = lower(?) or lower(p.tool) = lower(?)", (asked, asked, asked)).fetchall()
    if not found:
        found = bank.execute(f"{NEWEST} where p.tool like ?", (f"%{asked}%",)).fetchall()
    if len(found) == 1:
        return found[0]
    if not found:
        raise Refused(f"Nothing in the bank is \"{asked}\". `narro bank find` lists what is there.")
    names = []
    for post in found:
        names.append(f"{post['tool']} ({post['url']})")
    raise Refused(f"\"{asked}\" is {len(found)} posts: {'; '.join(names)}. Give the link.")


def patterns(bank, field=None) -> list:
    """How many of the watched videos have each element, and the views in the middle of them."""
    watched = bank.execute(f"{NEWEST} where n.note is not null" + (" and p.field = ?" if field else ""), (field,) if field else ()).fetchall()
    views = {}
    for post in watched:
        for row in bank.execute("select element from elements where url = ?", (post["url"],)):
            views.setdefault(row["element"], []).append(post["views"] or 0)
    counted = []
    for element, seen in views.items():
        counted.append((element, len(seen), len(watched), sorted(seen)[len(seen) // 2]))
    counted.sort(key=lambda each: (-each[1], each[0]))
    return counted


def due(bank, days: float = STALE_DAYS) -> list:
    """The posts whose counts were last read longer ago than that."""
    before = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    return bank.execute(f"{NEWEST} where r.read_at is null or r.read_at < ? order by r.views desc", (before,)).fetchall()


def short(count) -> str:
    if count is None:
        return "-"
    for size, letter in ((1_000_000, "m"), (1000, "k")):
        if count >= size:
            return f"{count / size:.1f}{letter}"
    return str(count)


def print_posts(posts) -> None:
    if not posts:
        print("Nothing found.")
    for post in posts:
        print(f"{short(post['views']):>7}  {post['tool']}  {post['handle'] or ''}  [{post['field'] or 'general'}]{'' if post['watched'] else '  not watched yet'}")
        print(f"         {post['shows'] or ''}")
        print(f"         {post['url']}")


def print_post(bank, post) -> None:
    print_posts([post])
    print(f"         {post['style'] or ''}, posted {post['posted'] or 'on an unknown day'}")
    print("views read:")
    for reading in bank.execute("select * from readings where url = ? order by read_at", (post["url"],)):
        print(f"  {reading['read_at'][:16]}  {short(reading['views'])} views  {short(reading['likes'])} likes")
    kept = bank.execute("select note from notes where url = ?", (post["url"],)).fetchone()
    if not kept:
        return
    note = json.loads(kept["note"])
    hook = note.get("hook") or {}
    print(f"length: {note.get('seconds')} s, {note.get('shape')}")
    print(f"hook, to {hook.get('until')} s: {hook.get('picture')}  \"{hook.get('words') or ''}\"")
    print("shots:")
    for shot in note.get("shots", []):
        print(f"  {shot.get('from')} to {shot.get('to')}  {shot.get('kind')}: {shot.get('what')}")
    for name in ("cuts", "words", "pace", "sound", "ending", "seen"):
        if note.get(name):
            print(f"{name}: {note[name] if isinstance(note[name], (str, int)) else json.dumps(note[name], ensure_ascii=False)}")
    print(f"elements: {', '.join(note.get('elements', []))}")
    for lesson in note.get("lessons", []):
        print(f"worth copying: {lesson if isinstance(lesson, str) else said_in(lesson)}")


def add_verb(verbs) -> None:
    verb = verbs.add_parser("bank", help="search other people's demo videos: how they are made and how often they were seen")
    does = verb.add_subparsers(dest="does", required=True)
    search = does.add_parser("find", help="posts with all these words, the most seen first")
    search.add_argument("words", nargs="*")
    search.add_argument("--field", help="general, science or agent workflow")
    search.add_argument("--element", action="append", default=[], help="such as zoom-in or terminal; may be given more than once")
    search.add_argument("--views", default="0", help="at least this many, such as 100k")
    search.add_argument("--limit", type=int, default=20)
    does.add_parser("show", help="everything about one post").add_argument("post", help="its link, maker or tool")
    does.add_parser("patterns", help="what the watched videos have in common").add_argument("--field")
    does.add_parser("add", help="posts, readings or notes from a JSON file").add_argument("file")
    reading = does.add_parser("read", help="note a post's counts as they are now")
    reading.add_argument("post")
    for count in COUNTS:
        reading.add_argument(f"--{count}")
    does.add_parser("due", help="posts whose counts were not read lately").add_argument("--days", type=float, default=STALE_DAYS)


def run(args, studio: Path) -> None:
    bank = open_bank(studio)
    if args.does == "find":
        least = number(args.views)
        if least is None:
            raise Refused(f"\"{args.views}\" is not a number of views, such as 100k.")
        print_posts(find(bank, " ".join(args.words), args.field, args.element, least, args.limit))
    elif args.does == "show":
        print_post(bank, one(bank, args.post))
    elif args.does == "patterns":
        for element, count, watched, middle in patterns(bank, args.field):
            print(f"{count:>3} of {watched}  {element}  (half of them over {short(middle)} views)")
    elif args.does == "add":
        for kind, count in add(bank, Path(args.file)).items():
            print(f"{count} {kind}{'' if count == 1 else 's'} kept")
    elif args.does == "read":
        post = one(bank, args.post)
        entry = {
            "url": post["url"],
            "source": "read by hand",
        }
        for count in COUNTS:
            entry[count] = getattr(args, count)
        with bank:
            keep_reading(bank, entry, now())
        print_post(bank, one(bank, post["url"]))
    elif args.does == "due":
        print_posts(due(bank, args.days))
