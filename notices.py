#!/usr/bin/env python3
"""Check messages.txt and turn it into notices.json, the list our tools read.

  python3 notices.py                 check only
  python3 notices.py --out FILE      check, then write the list

Exit 0 when every message is good, 1 when one is not (nothing is written). Python 3.11+, no packages.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

NYC = ZoneInfo("America/New_York")
FIELDS = ("level", "tools", "message", "start", "end")
LEVELS = ("urgent", "info")
MAX_CHARS = 280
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
# These words reach every AI assistant that uses our tools, so a link may only go to these sites.
LINK_SITES = ("beta.nyc", "open-data.nyc", "nyc.gov", "cityofnewyork.us", "ny.gov", "mta.info", "github.com/BetaNYC")


class Bad(ValueError):
    pass


def when(text: str) -> datetime:
    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text.upper(), fmt).replace(tzinfo=NYC).astimezone(timezone.utc)
        except ValueError:
            pass
    raise Bad(f'"{text}" is not a time. Write it like 2027-01-31 9:00 AM (New York time)')


def link_ok(url: str) -> bool:
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username or parts.port:
            return False
    except ValueError:
        return False
    host = parts.hostname or ""
    for site in LINK_SITES:
        want, _, path = site.partition("/")
        if host == want or (not path and host.endswith("." + want)):
            if not path or parts.path.lower().startswith(f"/{path.lower()}/"):
                return True
    return False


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
    if len(text) > MAX_CHARS:
        raise Bad(f"message is {len(text)} characters. The most is {MAX_CHARS}")
    if not text.isprintable():
        raise Bad("message has a hidden character. Type it again by hand")
    for url in re.findall(r"\S*://\S*", text):
        if not link_ok(url.rstrip(".,;:!?)")):
            raise Bad(f"the link {url} is not on our list of sites ({', '.join(LINK_SITES)})")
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


def main(argv: list[str]) -> int:
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    notices, problems = parse(Path(__file__).with_name("messages.txt").read_text(encoding="utf-8"))
    for p in problems:
        print(f"PROBLEM  {p}")
    if problems:
        print("Nothing was published. The last good list stays up.")
        return 1
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for n in notices:
        state = "over" if n["end"] <= now else "waiting" if n["start"] > now else "showing"
        print(f"ok  {state:8} {n['level']:7} {', '.join(n['servers'])}: {n['text']}")
    print(f"{len(notices)} message(s), all good.")
    if out:
        Path(out).write_text(json.dumps({"version": 1, "notices": notices}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
