---
name: watch
description: Watch a video - see its cuts, frames and words with times. Use when the user shares a video file or link and asks what's in it, why it works, where people drop off, how it's paced, or says "watch this".
---

# Watch a video

First time only: `pip install -r .claude/skills/watch/requirements.txt`

1. Run `python3 .claude/skills/watch/watch.py "<file or link>"`. The last line it prints says where the output folder is.
2. Read `report.md` there: every cut, how long each shot lasts, and every word with its time.
3. Look at `shots.jpg` (one frame per shot), then the `strip_*.jpg` sheets for the seconds that matter.
4. Answer with times. "The first cut comes at 2.4 s, before the first full sentence ends" is useful. "It's fast-paced" isn't.

Know the limits, and say so when they matter:
- You see frames, not motion. Don't describe how a move feels between two frames.
- You don't hear the music. The beat number is a guess, and speech can fool it.
- A slow fade between two shots does not count as a cut. Trust the frames over the shot table.
- If the download fails, ask for the file. Never describe a video you didn't get.
