# A more natural voice for the film (candidate, 31 Dec 2026)

Status: not used for this post. On 31 Dec 2026 the founder decided to leave the scheduled post as it is, with the first voice (`../source/`). Do not swap the film in Buffer.

- **Voice:** made from a written description with Qwen3-TTS 1.7B VoiceDesign, then held steady with Qwen3-TTS 1.7B Base, both
  Apache 2.0 and run on our own machine at no cost. Nobody real was copied. `narrator-sample.flac` is the voice; use it again for
  later Reels so that they sound like one narrator. The AI's own line stays with the older voice on purpose.
- **Instagram:** still a computer-made voice, so `isAiGenerated: true` stays on.
- **Script:** `P` in `take_v.py`. Spoken style, read in seven longer passages instead of 18 short lines.
- **Steps:** `cast_q.py` (describe voices) → `take_b.py` (four takes of every passage) → `pick.py` (best take of each: no wrong word,
  lively pitch, steady pace and tone) → `plan5.py` (place the voice; writes the clock the picture follows) → `render5.js` with
  `film5.js` → `mix5.py`.
- **Checked:** every word heard by a transcription of the final mix; passages start and end in silence; 44.0 s, 1080×1920,
  -14.6 LUFS, peak -1.5 dB. How natural it sounds is for a person to judge.
