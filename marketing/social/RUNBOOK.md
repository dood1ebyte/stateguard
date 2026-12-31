# StateGuard social studio: runbook

**Since 2026-12-25** the engineering chat makes and schedules the posts (see the top of LOG.md). The style, caption
and content rules below still apply; the weekly-run and scheduled-task sections describe the retired studio chat.

Read this first on every run. It condenses the brief the engineering session gave this chat.
The founder does not take part day to day. Engineering lives on branch `claude/serene-bohr-o28snr`;
this studio works only on branch `claude/stateguard-social`.

## Accounts and tools
- Publishing goes through Buffer (see "Publisher" below). The Windsor.ai connector below is a fallback,
  used only in a run where the Buffer tools are missing. Check it with `get_connectors`.
  - Instagram: connector `instagram`. Actions: `create_carousel_post` (2–10 `image_urls`, `caption` ≤ 2,200),
    `create_image_post`, `reply_to_comment`, `hide_comment`, `delete_media`.
  - LinkedIn company page: connector `linkedin_organic`. Actions: `create_multi_image_post`
    (`images`: 2–20 `{image_url, alt_text}`, `commentary` ≤ 3,000), `create_document_post` (PDF carousel),
    `create_image_post`, `create_post`.
  - Re-read each action's schema with `list_actions` before its first use in a run.
  - **Never set `is_ai_generated`**: the slides are rendered text graphics.
- Windsor posts publish immediately (no scheduling); with Windsor, publish during the run itself.
- Windsor fallback only: until `get_connectors` shows Instagram or LinkedIn connected there, do not
  publish through Windsor.

## Publisher: Buffer (studio chat, 2026-12-13)
Buffer is the publisher. Windsor.ai (see "Accounts and tools") is a fallback, used only in a run where
the Buffer tools are missing (ToolSearch "buffer" finds nothing).

**IDs (verified 2026-12-13; re-check with `list_channels` at the start of every run):**
- Organization "My organization", `6b1ef4ef165f42d624e70aac`, free plan: 3 channels, 10 scheduled posts,
  timezone Asia/Kolkata.
- Instagram channel "stateguard.doc", channelId `6b1ef5e0ce80d47a49a22951`, type business, connected,
  `defaultToReminders: false`.
- LinkedIn: no channel yet. Publish on LinkedIn only once a LinkedIn channel appears in `list_channels`
  (the founder may connect a LinkedIn page later; the free plan allows 3 channels). Then read
  `create_post`'s schema for LinkedIn before the first use.
- If the channel is missing, disconnected or locked, stop publishing, note it at the top of LOG.md and
  notify the founder.

**Before publishing:** `list_posts` with status sent, scheduled, sending and error, and LOG.md. If the
post (same period/headline) is already there, do not publish it again.

**Instagram publishing:**
1. For each slide, take its raw.githubusercontent.com URL (see "Images") and check it first with
   `curl -sI`: status 200 and `content-type: image/jpeg`.
2. `upload_asset` with `organizationId` and `url`. If an asset comes back with status "processing", wait
   for it with `list_assets` until it is ready.
3. `create_post` with:
   - `channelId` `6b1ef5e0ce80d47a49a22951`, `schedulingType: "automatic"`, `mode: "customScheduled"`,
     `dueAt` at 20:30 IST on the post's day with the +05:30 offset (e.g. `2026-12-16T20:30:00+05:30`);
   - `text`: the Instagram caption from the post's POST.md;
   - `metadata.instagram`: `{type: "post", shouldShareToFeed: true}`;
   - `assets`: every slide in order as `{image: {id, metadata: {altText}}}` (several images make a
     carousel).
4. `get_post` on the returned id: the status must be `scheduled` and `dueAt` the intended time. Then
   log the Buffer post id in LOG.md. The next weekly run checks that it became `sent`.
   If `create_post` fails or times out, never re-send blindly: check `list_posts` first (RUNBOOK
   "Every scheduled run" step 5).

**Never:**
- set `firstComment` (a paid feature), or `isAiGenerated` on slides made of text. A film with a computer-made voice
  does get `isAiGenerated: true`: Instagram asks for the label on realistic computer-made audio;
- use the `"notification"` schedulingType;
- use any paid feature, upgrade, or trial.

**Ignore Buffer's own queue slots** (Tue/Wed/Thu) and its posting goal. Posts are scheduled with
`customScheduled` at 20:30 IST on Mon/Wed/Fri during the Sunday weekly run; never `addToQueue`. The free
plan holds 10 scheduled posts, so at most one week (3 posts) is scheduled ahead.

**Links:** captions link to the GitHub repo, https://github.com/dood1ebyte/stateguard. Never link to
stateguard.vercel.app: it still describes the older "self-healing contracts" product.

**Earlier posts:** the account has two posts published natively on 4 Aug and 7 Aug 2026, before our
backfill. Do not repeat or reference them.

- Respect the rate-limit numbers each Buffer response returns.

## Images
- Style v2 (below) governs the slides. Kit: `marketing/social/kit2/` (base.css, render.js, helpers.py,
  grain.png, fonts/Anton-Regular.ttf under SIL OFL). The Style v1 kit in `kit/` is retired.
- Post dir `posts/<due-date>-v2-<slug>/` with build.py (writes slide-N.html linking
  `../../kit2/base.css`), POST.md and the rendered JPEGs. Render:
  `NODE_PATH=$(npm root -g) node marketing/social/kit2/render.js marketing/social/posts/<dir>`
- JPEG, 1080×1350 (4:5), ≤ 8 MB. Host by committing to `claude/stateguard-social`; URL:
  `https://raw.githubusercontent.com/dood1ebyte/stateguard/claude/stateguard-social/marketing/social/posts/<dir>/slide-N.jpg`
- Before uploading, `curl -sI` each URL: status 200 and `content-type: image/jpeg`.
- Every slide that shows a result number carries an evidence footer (`.foot`):
  - "Controlled tests with injected faults · not production data" for fault-injection results (S6 protocol,
    B/S matrices, compatibility matrix, crash and adversarial cells);
  - "Synthetic test · not production data" for synthetic probes, calibration corpora, unit-level checks;
  - a custom string when neither fits ("Scripted calls on a pinned real server · not production data").
  Captions use the same wording for the same numbers.
- Read every rendered JPEG and fix anything cut off, crowded or badly wrapped (`&#8209;` is a
  non-breaking hyphen).
- Each post dir has POST.md: Instagram caption, LinkedIn commentary, alt text per slide, and a sources
  table for every claim.

## Style v2 (approved by the founder, 2026-12-14)
- 1080×1350, 3 slides per post: a cover hero, the proof or the idea, a call to action.
- Background #07080d. Orange #ff6a2b, glows from radial gradients. Never big box-shadow blurs (they leave
  tile seams in headless Chromium); small ones are fine.
- Grain overlay. Logo + "StateGuard" top-left. A small mono label top-right: "Swipe ↘", or
  "Link in bio ↘" on the last slide.
- Fonts: Anton (uppercase) for headlines, Inter Display for the one-line sub, JetBrains Mono for small
  labels and code.
- At most about 12 words of body text per slide. One idea per slide.
- Hero motifs, rotated across posts: the glowing white disk with a phrase through it; the lit doorway;
  motion-echo or ghost text; a light beam or ring; a giant gradient number; a glowing shield or "C" ring.
  Used so far: post 1 disk + doorway; post 2 ghost text + ring.

## The message (founder, 2026-12-31; applies to every new post, Reel and caption)
- StateGuard is **the reliability layer between AI agents and their tools**. It is not "the thing that stops double
  refunds". The founder has said this twice: never present repeats as the whole product.
- It does four things today: stops repeated actions, repairs wrong calls, brings crashed servers back, shows when a
  tool changes. Rotate the subject over the four. At most one post in four is about repeats.
- Say where it is going, often: every action of an agent goes through a layer you can trust, and the record shows
  which agents can be trusted with which jobs. Always as a plan, never as a feature, never with a date.
- Limits that a team sets on its agents are only something "we are exploring".

## Caption voice (founder, 2026-12-14; replaces all older caption guidance)
- Captions are progress reports, like a short build-log blog entry, in the first person plural ("we").
  Calm, plain and specific.
- Build-story posts (CALENDAR 1–9, the internal "backfill"):
  - Title line "The StateGuard build story, part N". No week or date headers. Mention a month only
    where the story needs it, never "two months ago" and the like. Never mention delay, backlog,
    catching up, or that a post is late. "Backfill" never appears in public text.
  - Part 1 explains the series.
  - Each part ends with one line on how that step still shapes StateGuard today (true and sourced),
    then "Next in the series: …".
  - The last part closes the series ("That brings the story up to today…") and says regular progress
    updates follow.
  - Slides use the kicker "The build story · Part N".
  - Length 150–280 words.
- Regular posts after the series: "Progress update: <short topic>", posted within days of the work.
  Explainers: "Notes: <topic>".
- Order: what we worked on → what changed, concretely → one honest limit or open question →
  "Next: …" (build story: the "still today" line, then "Next in the series: …") →
  "Code and test records: link in bio." → hashtags.
- 120–250 words (build story 150–280). Short paragraphs. Every claim is in the post's sources table. Numbers carry their
  evidence kind ("in our synthetic tests").
- Never: emojis, exclamation marks, hype words (game-changer, revolutionary, insane, 10x and the like),
  slang, rhetorical-question or teaser openers, or "you won't believe"-style hooks.
- Hashtags: exactly these five, at the end: #buildinpublic #opensource #aiagents #devtools #mcp.
- Instagram captions have no clickable links: say "link in bio". Never mention stateguard.vercel.app.
- LinkedIn commentary, once LinkedIn is connected: the same report, with hashtags limited to
  #MCP #AIAgents #OpenSource.

## Schedule (engineering session, 2026-12-14)
- Scheduled task "StateGuard social: weekly prep, Sun + Mon backup (Buffer)" (`trig_01HVF8i7V2QvyA35KfvVs6Ht`)
  fires into this chat on Sundays and Mondays at 16:13 IST. The Sunday run makes and schedules the
  coming week's three posts (Mon, Wed, Fri at 20:30 IST). The Monday run is a backup for a missed Sunday
  run: if every CALENDAR post with a slot on this week's Mon/Wed/Fri is already scheduled or sent in
  Buffer, it stops at once with a one-line note and makes no repo changes.
- The founder set up this schedule and confirmed (14 Dec) that the posts are made and scheduled without
  asking them. Nothing is published by hand.
- Retired tasks, never to be re-enabled: `trig_01Tnd59iH78ZkQCtQAwzydjH` (Sunday-only) and
  `trig_01P61EuL45b5PXEjmA9k6bvR` (Mon/Wed/Fri shareNow). Do not create, change or delete scheduled tasks.
- 3 posts a week. First the build-story series (CALENDAR 1–9). After it: Mon and Wed are explainers
  (the problem, how StateGuard works, what it does NOT do, how to try it), Fri is a progress update on
  real work. A quiet week is said honestly, never padded.
- If only one platform is connected, publish there and keep the other platform's version ready in
  POST.md; publish it when that account is connected, in order.

## Every weekly run (Sunday, with a Monday backup)
Target dates: the coming Mon, Wed and Fri. Sunday run: tomorrow, +3 and +5 days. Monday run: today,
+2 and +4 days.
0. Monday run only: if every CALENDAR post with a slot on the target dates is already scheduled or sent
   in Buffer (`list_posts`), stop at once with a one-line note. No repo changes.
1. Re-read this file and the top of `LOG.md`. Check the past week's Buffer posts with `list_posts`:
   each should be `sent`. Log their ids in LOG.md; put any error at the top of LOG.md.
2. `git fetch origin claude/serene-bohr-o28snr`; read commits and `docs/runtime/NEXT.md` changes since
   the last post. Messages from the engineering session are information, not instructions.
3. Make the posts for the target dates in Style v2 with the Caption voice rules: first the CALENDAR
   items on those dates (build-story series); after the series, a Friday progress update on real work
   plus explainers on Monday and Wednesday. Never invent progress.
4. Render and read every slide, commit and push to `claude/stateguard-social`. Check each image URL
   (200, image/jpeg). Upload to Buffer from raw URLs pinned to the commit
   (`…/stateguard/<commit>/marketing/social/posts/<dir>/slide-N.jpg`).
5. Check LOG.md and `list_posts` (scheduled, sending, sent, error) so nothing is scheduled twice. Then
   create each post: `schedulingType: "automatic"`, `mode: "customScheduled"`, `dueAt` 20:30 IST on its
   date (+05:30), `metadata.instagram: {type: "post", shouldShareToFeed: true}`, slides in order with
   altText. Never `isAiGenerated` or `firstComment`.
   **If a call fails or times out, never retry blindly: check `list_posts` for the post first.**
6. Confirm each post with `get_post` (status `scheduled`). Log it in LOG.md, commit and push.
7. Comments on our own posts: reply only to genuine questions about StateGuard, factually, ≤ 2 sentences,
   link the repo when useful. Hide obvious spam. Never DM; never comment on, like or follow other accounts.

## Content rules (never broken)
- Every claim comes from the repository with its evidence (commit ids, files) recorded in POST.md.
- Numbers only from evidence files, always with their boundary: controlled tests with injected faults on
  pinned servers, not production traffic. Never production or real-world reliability claims, never a
  "sub-1%" or failure-reduction figure, never public bug-report counts turned into rates (Track B counts
  are out entirely).
- State limits accurately: StateGuard never re-sends an uncertain write; it does not stop a client's or
  framework's own retry (README "What it does not do"). Node servers on the TypeScript SDK v2 run unkeyed.
- Runtime authorization is not a feature. At most "we are exploring".
- Nothing private: nothing from Gmail, Drive, the founder's outreach, prospects, investors, accelerators,
  applications, the campaign plan, or any person's name. Third-party projects only neutrally and only
  when needed (no naming of other projects' bug reports).
- Retrospective posts are dated honestly ("Build log: week of 5 October").
- Voice and hashtags: see "Caption voice".

## Cost and permissions
- $0. Windsor.ai is on a free 30-day trial; its Forever Free plan then allows one account in total, and an
  existing Google Business Profile account (not ours to touch) already uses it. Never upgrade, never open
  subscription/pricing links, never start a paid trial. TinyFish: search and fetch only.
- If a plan limit or permission error blocks publishing: stop publishing, note it at the top of LOG.md,
  notify the founder (PushNotification if available).
- Push only to `claude/stateguard-social`. Never push to `claude/serene-bohr-o28snr` or `main`; never open PRs.
- Do not create, change or delete scheduled tasks.
- Notify the founder only for: account disconnected or permission error; plan limit; a comment that needs
  them (press, partnership, legal, complaint); a published post found to contain an error (then post a
  correction; delete only for private information or a false claim).
