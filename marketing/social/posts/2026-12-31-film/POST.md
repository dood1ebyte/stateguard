# Film: what StateGuard does, in 41 seconds

Instagram Reel, 1080×1920, 41.5 s, 30 fps. Scheduled by the engineering chat on the founder's word (31 Dec).
Caption: [caption.txt](caption.txt). The film is drawn by code in `source/` (needs the footage, the song and the
sound samples below, which are not in this repository because their licences do not allow passing them on).

`isAiGenerated` is set on this post. The rule against it was written for slides made of text; here the
story is told by computer-made voices, and Instagram asks for the label on realistic computer-made audio.

Second version (31 Dec): the founder found the first one hard to follow. A voice now tells one refund story in everyday
words, the screen shows a few words at a time, and the middle says what else StateGuard covers and does.

## Material
| What | From | Licence |
|---|---|---|
| Shop owner, two clips (4508, 4535) | Mixkit | Stock Video Free License: online ads allowed |
| Song "Let's Move", Michael Ramir C. (836) | Mixkit | Stock Music Free License: social media and online ads allowed |
| Sound effects | sonic-pi samples | CC0 |
| Voices | Kokoro, af_heart (story) and am_michael (the agent) | Apache 2.0 |

## Sources
| In the film | Evidence |
|---|---|
| "Only one refund was issued", 9 of 20 test runs | `benchmarks/no-reason/README.md`, `results.jsonl` |
| Refunds, emails, bookings, tickets | `benchmarks/other-jobs/README.md` (30 of 30 done twice each, 0 with StateGuard), `no-reason` |
| Databases, files, code | on record in `src/stateguard/known.json`; not part of the 290 runs |
| Works with any MCP server | README: a command or a URL; servers started inside code are a manual step |
| Fixes small mistakes | `benchmarks/wrong-arguments/README.md` |
| Restarts crashed tools | `benchmarks/seams-lab/README.md` |
| Spots changed tools | README, "When a server changes under you": it tells, it does not block |
| 290 tests, 212 did the job twice, none with StateGuard | 54 + 11 + 57 + 90 of 60 + 60 + 80 + 90: `no-reason`, `retrying-agent`, `restarted-job`, `other-jobs` |
| Agents with neither the retry rule nor a restart did not repeat a refund | 0 of 90 (`no-reason`), 0 of 33 (`retrying-agent`) |

Limits said in the caption: own controlled tests on practice servers, faults caused on purpose. The founder asked
for a short caption with the repository in it; five hashtags is Instagram's maximum, and this set has one broad tag.
