# watch

Can your AI tell you why a video works?

**Not if it can't see it.** A chat that only gets a title and a caption has to guess.

![Six frames from a small film about a ball, each labeled with its shot number, start time and length](pictures/shots.jpg)

> **video = frames + times + words**

`watch.py` takes a video apart into those three. Then the AI has something to look at.

## Try it

**Goal:** see a film the way your AI will.
**Rules:** one film, 11 seconds, drawn on your own computer.

```bash
git clone https://github.com/raph-lee/watch
cd watch
pip install -r requirements.txt
python3 make_sample.py
python3 watch.py sample.mp4
```

`make_sample.py` draws the ball film above. On a Mac it narrates too. The first time `watch.py` hears a video, it fetches a speech model (about 500 MB), once.

You get a folder:

| File | What it is |
|---|---|
| `report.md` | every cut, how long each shot lasts, every word with its time |
| `shots.jpg` | one frame per shot, like the picture above |
| `strip_01.jpg` ... | frames at a steady pace, so nothing hides between cuts |

Part of the real report for the ball film:

| # | start | length | motion | words in this shot |
|---|---|---|---|---|
| 1 | 0.00 | 2.40 | 0.2 | This is a ball. It has one job. |
| 2 | 2.40 | 1.60 | 1.8 | Roll. Nobody |
| 3 | 4.00 | 1.00 | 0.0 | told it about the stairs. |
| 4 | 5.00 | 0.60 | 0.0 |  |
| 5 | 5.60 | 2.20 | 1.0 |  |
| 6 | 7.80 | 2.80 | 0.2 | It will try again tomorrow. |

Shots 4 and 5 are the eye and the fall. Nobody talks, and the table shows it.

## Now your own

```bash
python3 watch.py my-video.mov
python3 watch.py "https://..."
python3 watch.py talk.mp4 --no-speech
```

Links are for videos you're allowed to download. If it guesses the language wrong, add `--lang en`.

**In Claude Code**, clone it into your project as a skill. Then say "watch this" and give it a file or a link.

```bash
git clone https://github.com/raph-lee/watch .claude/skills/watch
pip install -r .claude/skills/watch/requirements.txt
```

## Questions worth asking

- What's on screen in the first second, before anyone talks?
- Which shot lasts too long?
- Where do the words and the picture say the same thing twice?
- Here are my best three and my worst three. What do the first frames have in common?

## Does it find the cuts?

I checked it by eye on ten real edits: a fight clip, a phone ad full of jump cuts, a paper collage, a shot that lasts a third of a second. After some tuning on those, it caught every hard cut I could find. It leaves out whip pans, text popping in and things that only move fast.

## What it can't do

- It gives frames, not motion.
- It doesn't hear music. The beat number is a guess, and a voice can fool it.
- A slow fade doesn't count as a cut.
- I've run it on a Mac. Windows and Linux should work, but I haven't checked.
- A long video gets fewer frames a second. `--fps 4` brings them back.

It runs on your computer. The video goes nowhere until you show the sheets to an AI.

---

I'm [Raph](https://github.com/raph-lee). I run entire brands alone, with a team of AI agents. This is one of the tools we use.

[MIT license](LICENSE): take it, change it, make something.
