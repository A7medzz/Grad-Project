# 0001 — Social connector: twitterapi.io as the first (pilot) reaction source

Status: accepted for the development pilot · 2026-12-09 · Relates to DEC-09 (reaction source), DEC-11 (retention), stage 07

## Context
F05 (evidence leads), F06 (same-event coverage) and F07 (reactions) need public posts. The official X API is
expensive for a student project; the repository research doc says "do not build around unofficial scrapers or
services advertising unlimited access". The product owner asked to use twitterapi.io, a third-party pay-per-use
service, as a universal source for now.

## Options
| Option | Cost (100-post reaction run) | Access stability | Terms risk | Effort |
|---|---|---|---|---|
| Official X API (Basic) | fixed monthly fee, far above the pilot budget | high | low | medium |
| twitterapi.io (third party) | ~$0.026 (15 credits/post, 100k credits = $1, incl. 60 reply-context posts) | medium: depends on a vendor not affiliated with X | medium | low |
| Self-built scraper | $0 cash, high maintenance | low | high | high |
| No automatic source (manual import only) | $0 | n/a | none | none, but fails the F07 "automatic discovery" requirement |

## Decision
twitterapi.io behind a `Connector` adapter (core/social.py), capped per run (posts, calls) and per day
(PLATFORM_SOCIAL_DAILY_USD, default $0.50); key only in the git-ignored `.env`; failures end as explicit
`unavailable` / `partial` outcomes so the core investigation never depends on it.

## Consequences
- Conflicts with the research doc's advice: recorded here deliberately; the adapter boundary keeps a switch to an
  official or academic source a one-file change. Revisit before final validation (DEC-09).
- Collected posts are private to the investigation and stay out of public repositories and of `eval/data/`.
- First real call (2026-12-09) returned 402 `no_credits`: the key works, the account needs credit. Nothing was
  charged and the UI showed "Source unavailable".
