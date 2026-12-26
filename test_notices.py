import json
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import notices as notices_module
from notices import main, newest, parse

GOOD = """# a comment
- level: urgent
  tools: council, 311
  message: Legistar is down: answers may be a day old. See https://mcp.beta.nyc/status.
  start: 2026-12-26 9:00 AM
  end: 2026-12-27 6:00 PM

level: info
tools: all
message: Open Data Week is taking session ideas.
start: 2027-07-05 9:00 AM
end: 2027-07-31 23:59
"""


def change(old, new):
    assert old in GOOD
    return parse(GOOD.replace(old, new, 1))


class Notices(unittest.TestCase):
    def test_good_file_keeps_order_and_new_york_time(self):
        notices, problems = parse(GOOD)
        self.assertEqual(problems, [])
        self.assertEqual([n["level"] for n in notices], ["urgent", "info"])
        self.assertEqual(notices[0]["servers"], ["nyc-council-mcp", "nyc-311-mcp"])
        self.assertEqual(notices[0]["start"], "2026-12-26T14:00:00Z")  # winter
        self.assertEqual(notices[1]["start"], "2027-07-05T13:00:00Z")  # summer
        self.assertIn("down: answers", notices[0]["text"])

    def test_empty_file_is_fine(self):
        self.assertEqual(parse("# nothing\n\n"), ([], []))

    def test_each_mistake_is_named(self):
        for old, new, said in [
            ("  end: 2026-12-27 6:00 PM\n", "", "missing end"),
            ("2026-12-27 6:00 PM", "tomorrow", "is not a time"),
            ("2026-12-27 6:00 PM", "2026-12-25 6:00 PM", "end is not after start"),
            ("level: urgent", "level: loud", "Use urgent or info"),
            ("council, 311", "counsel", "no tool named counsel"),
            ("Legistar is down", "x" * 300, "The most is 280"),
            ("Legistar is down", "Legistar\u202e is down", "hidden character"),
            ("Legistar is down", "\U0001f600" * 141, "The most is 280"),
            ("2026-12-27 6:00 PM", "2027-03-14 2:30 AM", "clocks change"),
            ("2026-12-27 6:00 PM", "2027-11-07 1:30 AM", "clocks change"),
            ("  tools: council", "  tool: council", "does not start with"),
            ("PM\n\nlevel", "PM\nlevel", "blank line between"),
        ]:
            with self.subTest(said):
                _, problems = change(old, new)
                self.assertTrue(any(said in p for p in problems), problems)

    def test_links_only_go_to_our_list_of_sites(self):
        ours = "https://mcp.beta.nyc/status"
        for url in ("https://beta.nyc", "https://2027.open-data.nyc/x", "https://github.com/BetaNYC/mcp-notices",
                    "(https://beta.nyc/a?b=1#c),", "beta.nyc", "lab@beta.nyc", "at 9.30, e.g. on N.Y.C. time"):
            self.assertEqual(change(ours, url)[1], [], url)
        for url in ("http://beta.nyc", "https://notbeta.nyc", "https://beta.nyc.evil.com", "https://beta.nyc@evil.com",
                    "https://github.com/evil/x", "https://github.com/BetaNYC-fake/x", "javascript://beta.nyc",
                    "https://github.com/BetaNYC/../evil/x", "https://github.com/BetaNYC/%2e%2e/evil/x", "https://github.com/BetaNYC/x/..\\evil",
                    "https://beta.nyc/ok)[click](https://evil.com/x", "https://beta.nyc/a,https://evil.com", "[x](https://beta.nyc)",
                    "//evil.com", "evil.com/x", "www.evil.com", "github.com/evil/x", "https://b\u0435ta.nyc"):
            self.assertTrue(change(ours, url)[1], url)

    def test_published_list_leaves_out_what_is_over_and_has_a_limit(self):
        block = "level: info\ntools: all\nmessage: m{}\nstart: 2020-01-01 9:00 AM\nend: {}-01-01 9:00 AM\n\n"
        with TemporaryDirectory() as d, patch("notices.__file__", f"{d}/notices.py"), redirect_stdout(StringIO()):
            out = Path(d, "notices.json")
            source = "".join(block.format(i, 2021) for i in range(100)) + "".join(block.format(i, 2999) for i in range(40))
            Path(d, "messages.txt").write_text(source)
            self.assertEqual(main(["--out", str(out)]), 0)
            self.assertEqual(len(json.loads(out.read_text())["notices"]), 40)
            out.write_text("last good")
            Path(d, "messages.txt").write_text(source + block.format("x", 2999))
            self.assertEqual(main(["--out", str(out)]), 1)
            self.assertEqual(out.read_text(), "last good")


class Versions(unittest.TestCase):
    def ask(self, answer, wait=5):
        with patch("notices.read", side_effect=answer), patch("notices.NPM_WAIT", wait), redirect_stdout(StringIO()):
            return newest()

    def test_reads_only_a_plain_version(self):
        asked = []

        def good(url):
            asked.append(url)
            return {"version": "1.10.0"}

        self.assertEqual(self.ask(good), {s: "1.10.0" for s in notices_module.ON_NPM})
        self.assertIn("https://registry.npmjs.org/@betanyc/nyc-311-mcp/latest", asked)
        for odd in ({"version": "2.0.0-rc.1"}, {"version": 2}, {}, [], None, {"version": "1.2.٣"}):
            self.assertEqual(self.ask(lambda url: odd), {})

    def test_only_our_own_packages(self):
        self.assertEqual(len(notices_module.ON_NPM), 8)
        self.assertNotIn("mta-mcp", notices_module.ON_NPM)
        self.assertNotIn("socrata", notices_module.ON_NPM)

    def test_a_tool_npm_cannot_give_keeps_its_last_number(self):
        def some(url):
            if url == notices_module.PUBLISHED:
                return {"latest": {"nyc-311-mcp": "1.6.0", "nyc-budget-mcp": "2.2.0", "mta-mcp": "9.9.9", "nyc-record-mcp": "x"}}
            if "nyc-311" in url:
                return {"version": "1.7.0"}
            raise OSError

        self.assertEqual(self.ask(some), {"nyc-311-mcp": "1.7.0", "nyc-budget-mcp": "2.2.0"})

    def test_npm_hanging_or_down_still_publishes_the_messages(self):
        def hang(url):
            time.sleep(5)

        for answer in (hang, OSError):
            with TemporaryDirectory() as d, redirect_stdout(StringIO()), patch("notices.read", side_effect=answer), patch("notices.NPM_WAIT", 0.2):
                out = Path(d) / "n.json"
                start = time.monotonic()
                self.assertEqual(main(["--out", str(out), "--latest"]), 0)
                self.assertLess(time.monotonic() - start, 2)
                self.assertEqual(json.loads(out.read_text())["latest"], {})


if __name__ == "__main__":
    unittest.main()
