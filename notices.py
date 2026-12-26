#!/usr/bin/env python3
"""Check messages.txt and turn it into notices.json, the list our tools read.

  python3 notices.py                 check only
  python3 notices.py --out FILE      check, then write the list
  python3 notices.py --out FILE --latest   also add the newest version of each tool, from npm

Exit 0 when every message is good, 1 when one is not (nothing is written). Python 3.11+, no packages.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NYC = ZoneInfo("America/New_York")
FIELDS = ("level", "tools", "message", "start", "end")
LEVELS = ("urgent", "info")
MAX_CHARS = 280  # counted the way the reader (JavaScript) counts: most emoji are 2
MAX_MESSAGES = 40  # not over yet. Keeps the list under the 64 KB the reader accepts
# The short name people write -> the server's own name.
TOOLS = {
    "council": "nyc-council-mcp",
    "city-record": "nyc-record-mcp",
    "checkbook": "nyc-checkbook-mcp",
    "laws": "nyc-charter-laws-rules",
    "state": "nys-openlegislation-mcp",
    "311": "nyc-311-mcp",
    "budget": "nyc-budget-mcp",
    "data-registry": "ny-data-registry-mcp",
    "mta": "mta-mcp",
    "open-data": "socrata",
}
# Published on npm as @betanyc/<name>. The other two are not ours to announce: MTA is not on npm, and the
# bare name "mta-mcp" there is someone else's.
ON_NPM = [s for s in TOOLS.values() if s not in ("mta-mcp", "socrata")]
VERSION = re.compile(r"(0|[1-9][0-9]{0,5})(\.(0|[1-9][0-9]{0,5})){2}")
# These words reach every AI assistant that uses our tools, so a link may only go to these sites.
LINK_SITES = ("beta.nyc", "open-data.nyc", "nyc.gov", "cityofnewyork.us", "ny.gov", "mta.info", "github.com/BetaNYC")


class Bad(ValueError):
    pass


def when(text: str) -> datetime:
    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M"):
        try:
            clock = datetime.strptime(text.upper(), fmt)
        except ValueError:
            continue
        first, second = (clock.replace(tzinfo=NYC, fold=f).astimezone(timezone.utc) for f in (0, 1))
        if first != second:  # skipped in March, or there twice in November
            raise Bad(f'"{text}" falls in the hour when the clocks change. Pick a time before 1 AM or after 3 AM')
        return first
    raise Bad(f'"{text}" is not a time. Write it like 2027-01-31 9:00 AM (New York time)')


def site_ok(host: str, path: str = "") -> bool:
    for site in LINK_SITES:
        want, _, folder = site.partition("/")
        if folder:
            if host == want and path.lower().startswith(f"/{folder.lower()}/"):
                return True
        elif host == want or host.endswith("." + want):
            return True
    return False


def link_ok(url: str) -> bool:
    """A plain https link to one of our sites. Any character a page could read as the end of it is refused."""
    m = re.fullmatch(r"https://([a-z0-9.-]+)(/[A-Za-z0-9/_.~?=&#+-]*)?", url)
    if not m:
        return False
    path = re.split(r"[?#]", m[2] or "")[0]
    return not {".", ".."} & set(path.split("/")) and site_ok(m[1], path)


def bad_link(text: str) -> str | None:
    """The first link, or bare site name, that does not go to one of our sites."""
    for word in text.split():
        word = word.lstrip("(").rstrip(".,;:!?)")
        if "//" in word or "\\" in word:
            if not link_ok(word):
                return word
        else:  # many apps turn a bare name like example.com into a link
            for host in re.findall(r"(?:[\w-]+\.)+[^\W\d]\w+", word):
                if not site_ok(host.lower()):
                    return word
    return None


def one(fields: dict[str, str]) -> dict:
    missing = [f for f in FIELDS if not fields.get(f)]
    if missing:
        raise Bad("missing " + ", ".join(missing))
    level = fields["level"].lower()
    if level not in LEVELS:
        raise Bad(f'level is "{level}". Use urgent or info')
    names = [n.strip().lower() for n in fields["tools"].split(",") if n.strip()]
    unknown = [n for n in names if n != "all" and n not in TOOLS]
    if unknown or not names:
        raise Bad(f"no tool named {', '.join(unknown) or '(empty)'}. Use all, or: {', '.join(TOOLS)}")
    text = " ".join(fields["message"].split())
    length = len(text.encode("utf-16-le", "surrogatepass")) // 2
    if length > MAX_CHARS:
        raise Bad(f"message is {length} characters. The most is {MAX_CHARS}")
    if not text.isprintable():
        raise Bad("message has a hidden character. Type it again by hand")
    if link := bad_link(text):
        raise Bad(f"the link {link} is not a plain https link to one of our sites ({', '.join(LINK_SITES)})")
    start, end = when(fields["start"]), when(fields["end"])
    if end <= start:
        raise Bad("end is not after start")
    servers = ["all"] if "all" in names else [TOOLS[n] for n in dict.fromkeys(names)]
    return {"level": level, "servers": servers, "text": text,
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": end.strftime("%Y-%m-%dT%H:%M:%SZ")}


def parse(source: str) -> tuple[list[dict], list[str]]:
    """The messages in file order, and one plain sentence for each mistake."""
    blocks: list[tuple[int, dict[str, str]]] = []
    problems: list[str] = []
    fields: dict[str, str] | None = None
    for number, line in enumerate(source.splitlines(), 1):
        line = line.strip()
        if line.startswith("#"):
            continue
        if not line:
            fields = None
            continue
        key, colon, value = line.removeprefix("- ").partition(":")
        key = key.strip().lower()
        if not colon or key not in FIELDS:
            problems.append(f'line {number}: "{line[:40]}" does not start with one of: {", ".join(FIELDS)}')
            continue
        if fields is None:
            fields = {}
            blocks.append((number, fields))
        if key in fields:
            problems.append(f"line {number}: a second {key}. Leave a blank line between messages")
            continue
        fields[key] = value.strip()
    notices = []
    for number, block in blocks:
        try:
            notices.append(one(block))
        except Bad as err:
            problems.append(f"message at line {number}: {err}")
    return notices, problems


def newest(server: str) -> str | None:
    """The newest version on npm, or None: then copies of that tool just say nothing about versions."""
    try:
        with urllib.request.urlopen(f"https://registry.npmjs.org/@betanyc/{server}/latest", timeout=20) as res:
            version = json.loads(res.read(1_000_000)).get("version")
    except Exception as err:  # npm being down must never hold back an urgent message
        print(f"note     no version for {server}: {type(err).__name__}")
        return None
    return version if isinstance(version, str) and VERSION.fullmatch(version) else None


def main(argv: list[str]) -> int:
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    notices, problems = parse(Path(__file__).with_name("messages.txt").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    current = [n for n in notices if n["end"] > now]
    if len(current) > MAX_MESSAGES:
        problems.append(f"{len(current)} messages are not over yet. The most is {MAX_MESSAGES}")
    for p in problems:
        print(f"PROBLEM  {p}")
    if problems:
        print("Nothing was published. The last good list stays up.")
        return 1
    for n in notices:
        state = "over" if n["end"] <= now else "waiting" if n["start"] > now else "showing"
        print(f"ok  {state:8} {n['level']:7} {', '.join(n['servers'])}: {n['text']}")
    print(f"{len(notices)} message(s), all good.")
    if out:
        listing: dict = {"version": 1, "notices": current}
        if "--latest" in argv:
            listing["latest"] = {s: v for s in ON_NPM if (v := newest(s))}
            print("newest   " + ", ".join(f"{s} {v}" for s, v in listing["latest"].items()))
        Path(out).write_text(json.dumps(listing, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
