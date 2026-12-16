# Choosing a base for a feed filter

Snapshot date: 2026-12-16. Companions: [Decision cascade](decision-cascade.md)
(what the classifier does and why its thresholds are what they are) and
[Decision Models](decision-models.md) (the models themselves).

The POC lives in a local clone of `imbue-ai/bouncer`. This is the record of what
else was on the table, so the choice is revisit-able rather than re-researched.
Every row below was checked against the GitHub API or a shallow clone on
2026-12-16; the three claims that came from a research pass rather than from a
first-party check are marked **(unverified)**.

## What the base has to do

1. Classify every post on the timeline through a **local HTTP endpoint**
   (`POST /v1/systemone`), not an in-browser WebGPU model.
2. Carry a **per-phrase probability**, not one opaque verdict.
3. Be hackable: small enough to change the classifier and the UI without wading.
4. Ship a licence that permits publishing.
5. Cover the browsers actually used, **including Safari**.

## Candidates

| base | licence | src LOC | last push | browsers | classifier seam | verdict |
|---|---|---|---|---|---|---|
| **imbue-ai/bouncer** | **AGPL-3.0** (read `LICENSE.txt`, 661-line AGPLv3) | **28,256** TS | 2026-12-15 | Chrome MV3 (`min 137`), Firefox, **Safari**, plus iOS/Android apps in-tree | local = LiteRT-LM/WebGPU; HTTP only via an `openaiApiBase` override; generated manifest had **no localhost host permission** | best DOM layer, heaviest inheritance |
| **tshmieldev/sharp** | **MIT** (read `LICENSE`) | **8,686** TS | 2026-12-07 | Chrome, Firefox (`build`, `build:firefox`) | `Provider = openrouter \| openai \| anthropic \| custom` with `customBaseUrl`, and a **separate classifier provider + concurrency** | best shell, no Safari |
| adamnroman/slop-filter | MIT | 3,029 **(unverified)** | 2026-10-08 | not checked | Jev-keyed plain-language tags | reference only, stale |
| alexzomai/slop-block | MIT | small **(unverified)** | 2026-12-15 | not checked | Jev-keyed | reference only, 3 stars |
| insin/control-panel-for-twitter | **none declared** (all rights reserved) | 14,977 in `script.js` **(unverified)** | 2026-12-13 | Chrome, Firefox, Safari | none; DOM mute-keywords | licensing blocker |
| recalign/RecAlign | MIT **(unverified)** | not checked | 2023-12-04 | not checked | none | abandoned |
| userscript (Tampermonkey/Violentmonkey) | n/a | small | n/a | any | needs `GM_xmlhttpRequest` for localhost; no worker, no settings UI, no store | throwaway prototype only |

## Bouncer wins outright on one requirement: Safari

This is the deciding constraint against rewriting, and it is the one thing sharp
cannot do today. Verified by grep, not by store listing:

| | Bouncer | sharp |
|---|---|---|
| Safari mention in source | `build:safari`, `build:safari:dev`, `build:safari:no-ad` scripts, `manifest.safari.json` | **zero matches anywhere in the repo** |
| Build targets | `build`, `build:firefox`, `build:safari` | `build`, `build:firefox`, `dev:firefox` |
| Native shells | `Bouncer_xcode/` (macOS extension, iOS app, NotificationService), `Bouncer_android/` | none |

So "move to sharp" is not a shell swap for anyone who needs Safari or iOS: it is a
shell swap **plus** porting a Safari App Extension wrapper. Budget that as its own
piece of work, and note that Safari web extensions have to be packaged in an Xcode
project with an app container, which is exactly the thing Bouncer already
maintains.

## What Bouncer gets right that a rewrite would have to rebuild

- **`adapters/twitter/TwitterAdapter.ts` (1,038 lines) + `fiber-extractor.js`
  (516)** extract posts from the main-world React fiber tree: full text, quoted
  tweets, image URLs, reposts. That is real text rather than scraped rendered DOM,
  and it is the most expensive thing in the repo to reproduce.
- **Per-platform manifest generation** from `src/shared/platforms.config.json`,
  including the ABI decision to keep extra platforms in
  `optional_host_permissions` so a published update does not get the extension
  disabled for existing users (`generate-manifests.mjs`).
- **Verdict cache keyed per post**, with queue priority by viewport distance.
- **The "View filtered" review surface** with per-post reasoning, which is how you
  audit false positives instead of guessing at thresholds.

## Why sharp is the better shell anyway

- **MIT vs AGPL.** AGPL obligations only trigger on distribution or offering the
  software as a network service, so a personal local fork owes nothing today. The
  moment this is published or hosted, the licence picks the base for us.
- **8.7k lines vs 28.3k.** Bouncer's `src/background/pipeline.ts` is 1,716 lines
  and `src/content/ui.ts` is 5,192; sharp is Preact + Effect and is navigable.
- **The classifier is already a first-class concept.** sharp's
  `decisionMode: 'classifier'` has its own `classifierProvider`, `apiKeys`,
  `classifierConcurrency`, and a `requestPlan()` that differs per mode. That is the
  abstraction that had to be hand-rolled for Bouncer.
- **No inherited baggage.** Bouncer carries `firebase`, `hls.js`, `html-to-image`,
  Imbue identity auth plus a WebSocket manager, an X-Ads conversion pixel
  (`externally_connectable`, `twclid`), and two sibling native app trees.

### Porting our classifier to sharp

`systemone.ts` is ~260 lines and depends on nothing but `fetch` and two types, so
the port is small and known:

1. Copy `systemone.ts` and add a `systemone` provider entry beside `custom`.
2. `providerOrigins()` in `src/common/settings.ts` returns `[]` unless
   `url.protocol === 'https:'`. Accept `http:` for loopback only, and refuse it for
   non-loopback hosts.
3. Add the loopback host to the manifest. sharp ships
   `optional_host_permissions: ['https://*/*']`, which is https-only, so this needs
   an `http://127.0.0.1/*` grant as well.
4. Point the classifier provider at `127.0.0.1:8080`, model
   `cloudflare-clef-flash`.

## Decision rule

| if | then |
|---|---|
| personal POC, unreleased | **stay on Bouncer**. Its adapters are the expensive part and they are done. |
| Safari or iOS wanted now | **stay on Bouncer**. sharp has no Safari path at all. |
| publishing, or hosting for others | **move to sharp** (MIT). Budget the Safari wrapper separately. |
| want a UI that is actually hackable | **move to sharp**, same caveat. |

## Open work

- Re-check sharp for Safari support before any migration; it is a 35-star project
  moving quickly, and the absence today is a snapshot.
- If Safari is retired as a requirement, the AGPL question disappears and sharp
  becomes the default answer.
- Nothing here measures classifier quality; that is
  [Decision cascade](decision-cascade.md) and its open work.
