# Reels: how we start

Asked for by the founder on 31 Dec 2026: more Reels, not only static posts. Start with the film of 31 Dec, look at the
response, then build a routine. Nothing new is posted before that.

## Where we stand (Buffer, 30 Dec 2026)
| Post | People reached | Shares |
|---|---|---|
| 4 Aug (has watch time, so a video; personal tone) | 692, watched 11.5 s on average | 22 |
| Build story part 1 | 386 | 3 |
| Build story parts 2 to 7 | 9 to 27 each, median 23 | 0 |

## Decision on Thu 7 Jan, one week after the film (rule written before seeing the numbers)
- Reels first: the film reached 100 people or more AND was watched 12 s or more on average.
- One of the two: make two more short ones, then look again.
- Neither: change the opening and the subject before making more. The founder shares the film too, so say so with the result.
Also note: shares, follows, GitHub stars. Reach without stars or installs is not the goal.

## Format
- One idea, 20 to 35 seconds, 1080×1920. The first sentence is the whole problem, said and shown in the first 2 seconds.
- A voice tells it; at most a few big words on screen at a time; it must also work on mute.
- Everyday words first. One line for developers near the end. Last screen: the repository.
- Short caption, repository in it, five hashtags (Instagram's maximum). The build-story caption rules do not apply to Reels.
- Every number is from our tests and says so. `isAiGenerated: true` while the voice is computer made.
- Engine: `posts/2026-12-31-film/source/`. Footage and music stay out of the repository.

## Rhythm
One Reel a week from the week of 11 January, then two if the numbers hold. A Reel takes the place of a static post.

## First subjects, one use case each
| Opening | Evidence |
|---|---|
| This AI sent the same email twice. | `benchmarks/other-jobs` (30 of 30, 0 with StateGuard) |
| We switched the AI off in the middle of a job. | `benchmarks/restarted-job` (57 of 80, 0) |
| One wrong word, and the booking failed. | `benchmarks/wrong-arguments` |
| The tool changed overnight. Nobody told the AI. | README, "When a server changes under you" |
| One crash, and 9 of 10 AI apps lose the tool. | `benchmarks/seams-lab` |
| Watch us break an AI on purpose. | a real screen recording of `benchmarks/reproduce.py` |
| Why we are building this. | the founder, if they want to: a 20-second phone clip |
