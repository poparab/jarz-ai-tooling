# Lead Maps entry and editing - 2026-09-06

User authorized implementation, staging testing, and full production release,
including web and Android. Work was delegated to implementation/review agents;
the parent serialized release ownership with the concurrent inventory and B2B tasks.

## Tracked implementation

- POS backend: `a24609c57d5bd0915f52954021943f7ce52f9418`.
- Flutter: `619040ea234f0e42d31a0516e722cc57cef49a80`.
- Flutter includes the coordinated mixed-UOM inventory fixes through `f34cbb5`.
  Other tasks' uncommitted runtime changes were excluded using an isolated patch
  and clean release worktree.
- New/edit lead forms show a Maps card first, support Paste, preview, clear,
  retry and Open map, and preserve manual edits when suggestions change.
- Lead details have an Edit lead action and return existing editable fields.
- `jarz_pos.api.leads.preview_maps_link` provides immediate URL parsing or an
  expiring user-scoped ticket for short-link/Places worker lookup. Preview never
  writes a Lead. Link changes clear old coordinates; explicit blanks clear fields.
- Both environments have no configured Google Places/Maps API key. URL-embedded
  names and precise pins work; authoritative phone/address/website enrichment
  requires configuration. Do not claim arbitrary Maps links contain those fields.

## Verified evidence

- Backend CI `34005006248` passed, including staging app-volume restore steps.
- Local: 14 Maps/permission checks, 12 real-stack lead lifecycle checks,
  13 focused Flutter lead tests, targeted analysis, independent review passed.
- Flutter CI `34005829382`: all six jobs passed on exact `619040e`.
- Staging: lead create/get/edit/clear/permission checks passed with rollback.
  Included inventory fixture verified 4 boxes at 2.7 kg plus 1.5 kg = 12.3 kg,
  Bin/SLE correctness, balanced GL 123/123, and zero fixture leftovers.
- Browser: actual Maps Paste resolved Sydney Opera House, rendered its pin and
  filled lead name. Clearing the link retained a manually edited name. Existing
  lead Edit opened with saved Maps URL/pin and other fields populated; no existing
  lead was saved or modified during this UI check.
- Both servers: real background short-link lookup resolved Sydney Opera House
  at -33.8567844, 151.2152967 and retained the original short URL; no Lead write.
- Backend live on both at `a24609c`; production backup/migrate completed,
  185 custom fields and 54 DocTypes verified; each server had 22 health checks
  pass, zero failures. Only warning was no FCM sends in the preceding hour.
- Unchanged backend app heads: Woo `0a7cb36018f532f2bde9d9942d27818cdc39138a`,
  HRMS `e1481b5cd038657d82357d91a2d81cc84c707016`,
  courier `da230c06769b1164993420064588c6028d1d7445`.
- Staging web: `619040e`, main.dart.js SHA256
  `4b52da14a9337a9b329d6902f1968a815db1373e6d858ac7e7a37094797c77db`, HTTP 200.
- Staging Android run `34005829387`: full Shorebird APK `1.0.0+471`, Firebase
  distribution and `/pos/download/` verified; raw APK SHA256
  `7e87fb5dc1363d25f95eafa56adc67e5761694db8e8ac8b3f90e8b98548bc9de`.
  Minimum build advanced from 465 to 471; build 470 requires update.
- Production Android run `34006356058`: full Shorebird APK `1.0.0+471`, stable
  track, Firebase distribution and `/pos/download/` verified; raw APK SHA256
  `5af9e75ec1934ad79bbbc37b82995cf6284f0ef0a844e14d2ffc986d2c833a08`.
  Minimum build advanced from 465 to 471; build 470 requires update.
- Production web: `619040e`, main.dart.js SHA256
  `2481eef7d500995eb28671b4331a5757a6e88db21fdc94ba445bc75c22836efc`, HTTP 200.
  Published only after production APK publishing completed. Final public checks
  confirmed both environments on web `619040e`, APK 471, minimum/latest 471,
  and build 470 requiring update. Production served APK hash still matched the
  CI artifact after the web container rebuild. Release completed 2026-09-06.

## Release tooling observations

- Use the tracked release router PlanOnly and component scripts with independent
  backend/Flutter commit pins. Shared unrelated dirty source must never enter builds.
- Isolated worktrees require an exact process-scoped Git safe.directory for nested
  Dart metadata commands. Flutter/network commands required escalation for SDK cache
  access; do not delete startup locks to work around sandbox access.
- `remote_exec.ps1` works through current PowerShell with UTF-8 without BOM;
  legacy Windows PowerShell can prefix console input with a BOM. Wrap compound
  console probes with `exec(compile(source, label, 'exec'), globals())` so helper
  functions and generator expressions share the IPython namespace.
- Web builds rewrite four Linux/macOS generated registrants. Restore only those
  owned build-generated paths in isolated build worktrees before the next pin check.
- Serialize APK download publishing and web deployment: both rebuild pos-web.
  Web deployment must preserve the durable `/home/ubuntu/pos-web/downloads` bundle.
