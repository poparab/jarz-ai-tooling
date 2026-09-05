# Current work snapshot - 2026-09-06

Inspected local Git history/status. No fetch or live server verification is implied.
`origin/main` means the cached local remote-tracking ref at inspection time.

| Repository | Local main HEAD | Initial worktree |
|---|---|---|
| jarz_pos_mobile | b388be8 | Clean, equal to cached origin/main |
| jarz_pos | 629d545 | Clean, equal to cached origin/main |
| Woo_ERPNext | 0a7cb36 | Clean, equal to cached origin/main |
| jarz_courier | da230c0 | Clean, equal to cached origin/main |
| jarz_courier_mobile | 837129c | Clean, equal to cached origin/main |
| jarz-woo-plugin | 59a0d4a | Clean, equal to cached origin/main |
| jarz-ai-tooling | 18548d2 | Five pre-existing modified files |
| frappe_docker | 5204af1 | Ahead 4 / behind 324 cached upstream commits; untracked drift patch |

Tooling edits already present: `agents/debug-server.agent.md`,
`agents/deploy-to-production.agent.md`, `agents/deploy-to-staging.agent.md`,
`skills/flutter-release-ops/SKILL.md`, `templates/CLAUDE.md`. They include the newer
topic/release distinction. Preserve these edits; this migration did not author them.

## Recent work

- **Kanban/accounting:** backend 443db45..09e0e02 closes eleven order-cycle gaps:
  dispatch checks, partner fees, cancel rollback, outstanding amounts, collection
  changes. Woo 0a7cb36 prevents Delivered/OFD on undispatched invoices; mobile
  32e5e3b checks gates before the courier dialog. Sep 5 audit note reports live
  on both servers and 97/97 staging checks; not re-probed during this migration.
- **Address/search:** 44a4270 refuses fee-changing address moves on submitted
  invoices to prevent total/GL divergence. Search fixes: backend 2bb38a3, mobile
  71f001e prevents stale refreshes overwriting search results.
- **Reported pending handoff:** amendment pricing 6b6dce6 + test fix 629d545.
  Latest note says pushed, CI green, deployment pending. Local code confirms the
  commits; a release task must check if they have since shipped. A previously
  repaired invoice needs separate data/header follow-up; deployment alone does
  not heal it. Details in archive `amendment-price-list-loss.md`.
- **Flutter:** 1c5a6dd pins 3.44.6; 4b4250d adds real web CI build; 613cdf6 moves
  web push to dart:js_interop/package:web. Workflows confirm the pin and Chrome
  tests. 7707050 localizes user-facing errors; b388be8 fixes the related assertion.
- **Mobile releases:** latest Sep 5 note reports both flavors rebased to build
  464 at 613cdf6, Flutter 3.44.6, forced-update behavior verified on emulator.
  This is dated evidence. Earlier build-460/462 drift was resolved in that note;
  do not revive it as a new open incident without checking current releases.
- **Courier:** Sep 2 backend d6630f8/client 837129c improve iPhone/OwnTracks setup
  and foreground browser reporting; da230c0 decouples tracking tests from stubs.
- **B2B:** pricing baseline/tier behavior, visits, contacts/journeys, labels and
  Instagram enrichment. Latest note reports 97 verified handles written on both
  servers and 270 review candidates unwritten. Pipeline: `.scratch/b2b-instagram`.
  Match by source brand ID, preserve existing values, require location evidence.
  No data changes were performed during this migration.

## Known stale claims

- The Sep 3 B2B pricing note says undeployed; later releases contain newer commits.
  Check live state before using that as today's backlog. Its header-pricing issue
  is addressed by the newer amendment work; existing data is a separate concern.
- Local-v15 claims are obsolete: source now says Frappe 16.13.0 / ERPNext 16.12.0.
  Runtime/site health was not checked.
- `jarz_pos_mobile/.github` IS an independent Git repo, despite a conflicting
  deploy-serialization note. The mobile repository begins at `jarz_pos_mobile/jarz_pos`.
- `server-config`, root helpers, artifacts and lead corpora are outside product
  repos. Preserve them; do not assume Git can recover them.
- Do not reset/pull the divergent infrastructure checkout during ordinary app
  work; review its local history and drift patch in a dedicated task.
