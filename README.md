# BetaNYC messages

Short notes that BetaNYC's civic data tools show to the people who use them. This file is public. Put nothing private in it.

The tools at [mcp.beta.nyc](https://mcp.beta.nyc) read this list. A change shows up in about 15 minutes. Copies of the tools on your own computer do not read it yet.

The list also holds the newest version number of our eight tools on npm (not `mta` or `open-data`), read every morning. You never type those.

## Add a message

1. Open [messages.txt](messages.txt) on GitHub and press the pencil.
2. Add a message like this. Leave a blank line between messages.

   ```text
   level: urgent
   tools: council
   message: Legistar is down. Council answers may be a day old.
   start: 2026-12-26 9:00 AM
   end: 2026-12-27 6:00 PM
   ```

3. Press **Commit changes**. A checker reads the file. If something is wrong, GitHub shows a red X, says which line, and the last good list stays up.

Times are New York time. A message turns itself off at its end. To stop one early, delete it.

Noel approves the words of every message.

## Two levels

| Level | Use it for | Where it shows |
|---|---|---|
| `urgent` | Maintenance, or something is down | On every answer from the tools you name |
| `info` | Events and calls to take part | When someone connects, and when they ask about BetaNYC |

At most two urgent and two info messages show at a time. If there are more, the ones highest in the file win.

## Names for `tools`

`all`, or one or more of these with commas: `council`, `city-record`, `checkbook`, `laws`, `state`, `311`, `budget`, `data-registry`, `mta`, `open-data`.

## Rules the checker holds

- Every message has all five lines, and ends after it starts.
- A message is at most 280 characters. An emoji counts as 2.
- At most 40 messages that are not over yet.
- No start or end in the hour when the clocks change.
- Links are plain `https://` links, and go only to sites on the list in [notices.py](notices.py). These words reach many people's AI assistants, so we keep the list short.

Check it on your own computer: `python3 notices.py`. Run the tests: `python3 -m unittest`.

## If "a newer version" notes stop

GitHub turns off the morning run when nothing in this repo changes for 60 days. Any edit to `messages.txt` still reads the versions. To turn it back on: **Actions**, **publish**, **Enable workflow**.

## License

MIT. BetaNYC, a project of the Fund for the City of New York.
