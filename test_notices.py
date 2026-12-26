import unittest

from notices import parse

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
            ("  tools: council", "  tool: council", "does not start with"),
            ("PM\n\nlevel", "PM\nlevel", "blank line between"),
        ]:
            with self.subTest(said):
                _, problems = change(old, new)
                self.assertTrue(any(said in p for p in problems), problems)

    def test_links_only_go_to_our_list_of_sites(self):
        ours = "https://mcp.beta.nyc/status"
        for url in ("https://beta.nyc", "https://2027.open-data.nyc/x", "https://github.com/BetaNYC/mcp-notices"):
            self.assertEqual(change(ours, url)[1], [], url)
        for url in ("http://beta.nyc", "https://notbeta.nyc", "https://beta.nyc.evil.com", "https://beta.nyc@evil.com",
                    "https://github.com/evil/x", "https://github.com/BetaNYC-fake/x", "javascript://beta.nyc"):
            self.assertTrue(change(ours, url)[1], url)


if __name__ == "__main__":
    unittest.main()
