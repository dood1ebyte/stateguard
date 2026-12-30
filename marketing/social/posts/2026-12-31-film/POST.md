# Film: StateGuard in 41 seconds

Instagram Reel, 1080×1920, 41.5 s, 30 fps. Scheduled by the engineering chat on the founder's word (31 Dec).
Caption: [caption.txt](caption.txt). The film is drawn by code in `source/` (needs the footage, the song and the
sound samples below, which are not in this repository because their licences do not allow passing them on).

`isAiGenerated` is set on this post. The rule against it was written for slides made of text; here the agent's one
spoken line is a computer-made voice, and Instagram asks for the label on realistic computer-made audio.

## Material
| What | From | Licence |
|---|---|---|
| Shop owner, two clips (4508, 4535) | Mixkit | Stock Video Free License: online ads allowed |
| Song "Let's Move", Michael Ramir C. (836) | Mixkit | Stock Music Free License: social media and online ads allowed |
| Sound effects | sonic-pi samples | CC0 |
| Voice | Kokoro, voice am_michael | Apache 2.0 |

## Sources
| In the film | Evidence |
|---|---|
| "Only one refund was issued", 9 of 20 test runs | `benchmarks/no-reason/README.md`, `results.jsonl` |
| 756 of 756 wrong calls repaired | `benchmarks/README.md` |
| 1 of 10 clients recovers, 10 of 10 with StateGuard | `benchmarks/README.md` (seams-lab) |
| 290 AI agent runs, 212 did the job twice, none with StateGuard | 54 + 11 + 57 + 90 of 60 + 60 + 80 + 90: `no-reason`, `retrying-agent`, `restarted-job`, `other-jobs` |
| Agents with neither the retry rule nor a restart did not repeat a refund | 0 of 90 (`no-reason`), 0 of 33 (`retrying-agent`) |

Limits said in the caption: own controlled tests on practice servers, faults caused on purpose; a held call that never
ran needs someone to look; not yet run against a real payment provider.
