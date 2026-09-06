# Mixed UOM counts and ingredient alternatives — 2026-09-06

User requested simultaneous UOM counting, combined ingredient totals across
brands, interchangeable recipe ingredients, delegated implementation, staging
verification, and production release. Third brand mentioned was only an example.

## Current release status

Complete on staging and production. Final backend is
`da09101cf7917b393fc227c244571744c3c8f143`; final Flutter/web/mobile is
`fe5e0c15352b589342feb55f93b2a63cb4ea3add`. Production Android build 479 is a
full Shorebird release (`1.0.0+479`) distributed through Firebase and the staff
download page. Production update floor/latest are 479/479.

Production web `main.dart.js` SHA256 is
`f7fd4bd74aed00906c070a808837f134dd12c7f2715698fee9801e322b49b62e`; served
APK SHA256 is
`a37816d9bbef64a0c4ae2c0e7a451991c1f4b3194dbdd057b7920a801616fc88`, matching
workflow artifact 34039190870. Root, `/pos/`, `frappe.ping`, workers, queues and
scheduler were healthy. Read-only production catalog proof returned Aldia
3.547 Kg + Puratos 25 Kg = 28.547 Kg, with Box factors 2.7 and 5.0.

The final B2B-only staging checkout proof preserved Sample base
`price_list_rate=120`, applied the policy 100% discount, waived shipping, and
submitted a zero-total invoice inside a blocked-commit transaction. Rollback
left zero user/customer/address/invoice/GL/SLE/payment/courier residue. The UI
also preserved Sample purpose, reason, base/effective prices and zero totals
after exact hash-route reload; no UI order was submitted. Disposable fixtures
were deleted and the unrelated ILO checksum was identical before and after.

## Code and behavior

- Mixed count backend `ace9392`; final Flutter draft/cache fix `f34cbb5`.
  Repeated lines for one actual item convert configured UOM factors and sum into
  one Stock Reconciliation row. Example: 4 Box × 2.7 + 1.5 Kg = 12.3 Kg.
  Nonfinite/negative quantities, invalid factors, overflow and conflicting
  per-item tracking/valuation metadata are rejected. Incomplete component edits
  invalidate confirmation and survive reload/remount; legacy caches migrate.
- Brand producer `b4c8c7eed854277976a1b9a6e2f2707ea6f010ff`; Flutter consumer
  `0542c84928da89b0ccf0bce1e59b952684d48aa4`. Explicit standard two-way
  `Item Alternative` links connect ingredients. No catalog inference or stock
  ledger merge. Brand code is committed/pushed; see release evidence below
  before assuming it is deployed.
- Inventory groups linked eligible items with matching Stock UOM. Each actual
  item retains its own UOM components. Blind entry hides system quantities;
  review shows combined signed/net stock and per-item discrepancies, including
  offsetting differences whose combined delta is zero. A partially counted
  linked group cannot submit even in spot-count mode.
- Manufacturing `get_material_options(bom_name, qty)` returns direct approved
  options, usable stock, rates and UOMs. Optional `material_selections` maps each
  original BOM item code to one actual selected item code. Preview, basket
  shortages, costing, transfer, finish and cancellation use the selected item.
  Stock Entry preserves `original_item` for traceability. Selection is manual;
  the system does not silently replace stale selections or automatically split
  one BOM component across brands. Saved baskets preserve explicit choices;
  removed/blocked choices need an explicit reset and block production meanwhile.

## Existing blueberry setup (verified read-only)

- Exact enabled item code `aldia blueberry`: Stock UOM Kg, Box factor 2.7.
- Exact enabled item code `Puratos Blueberry KG`: Stock UOM Kg, Box factor 5.
- Existing two-way Item Alternative already links them. Existing blueberry BOMs
  are authored in Kg. No new Item or link was needed for these two brands.
- Old `Puratos Blueberry` uses Nos; it is not part of this ingredient link.
  Dr baker and other blueberry-text matches were not automatically linked.
- Future equivalent brands require deliberate two-way links and their own
  configured Box factors. Ingredient membership must not be inferred by name.

## Current supported limits

Recipe alternatives must be enabled stock manufacturing items with the same
Stock UOM and a valid direct two-way link. Expired items and batch/serial-tracked
alternatives are rejected. Original BOM rows must use Stock UOM with conversion
factor 1: ERPNext native backflush can otherwise under-consume a selected item.
Two distinct originals cannot resolve to one actual item inside one Work Order,
because native transfer grouping loses original references. Sharing an actual
item across separate basket Work Orders is supported with aggregate shortages.
Inventory group networks may be transitive; recipe choices remain direct links.
Inventory total retains negative balances; manufacturing usable total clips
negative availability per option.

## Verification and release evidence

- Local backend: 125 focused real-Frappe mock/unittest checks passed using
  `--skip-before-tests`; these alone do not prove real posting behavior.
- Local rollback lifecycle probe separately passed selected transfer, cancel
  return, finish (chosen -1 Kg/-20 value, finished +1/+20), aggregate shortage
  (required 6, available 4, missing 2), permissions/link/UOM rejection, and zero
  temporary residue. WIP/finished shared an account locally, so GL was balanced
  with zero rows. All fixture commits were suppressed before setup.
- Final Flutter: 62 focused tests passed; rate-only selector follow-up 3 passed;
  focused analysis clean. Independent manufacturing and root inventory reviews
  cleared the final source. Tests include stale reset, draft cache, linked
  totals and component payload preservation.
- Full CI on 0542c849 found four existing base-production test fixture failures:
  the new material-options endpoint was unmocked and returned 404. Test-only
  descendant `df5ba1d2748d4c88565f94d51241b6ae50f02212` supplies a representative
  original option, scopes preview request counts, and adds explicit stale-choice
  Start/Clear coverage. All 79 affected tests passed; focused analysis clean.
- Staging lifecycle caught a real timestamp-ordering defect in the preexisting
  `_apply_posting_datetime`: receipt 06:08:12.290189 followed by scheduled start
  06:08:12.505453 became a transfer at 06:08:12, before the receipt. Diagnostic
  stock was sufficient, and cleanup was all zero. Backend descendant
  `705bc5dabc90008bbedda7c1f864f76a05f2f1d3` preserves fractional seconds;
  18 affected real-Frappe tests passed including mapping and Document cases.
  Do not mask this class of stock-ordering bug with sleeps in tests.
- Mixed counts released with backend `a24609c` / web `619040e` on both servers,
  Android 471 on both flavors; release owner verified Shorebird stable, Firebase,
  downloads and update floor. Runs: staging 34005829387 / production 34006356058.
  Staging UI displayed 12.3 Kg from 4 Box + 1.5 Kg; draft cleared without posting.
  Staging reconciliation probe verified Bin/SLE qty-after 12.3, stock value 123,
  GL debit/credit 123 and zero residue. ERPNext 16 absolute reconciliation SLE
  `actual_qty` is 0; verify `qty_after_transaction`, not a movement assumption.
- Brand release is pending combined B2B/inventory CI and deployment as of this
  entry. Final pending pins: backend 85d9e35, Flutter 71ecb9a. Sole combined
  release ownership was explicitly handed from B2B to this inventory root/Luna
  worker when the original lower workers became unavailable; our lower workers
  continued, with no reset credit used. Both tasks must accept staging before
  production. Do not infer deployment from Git alone.
- Browser acceptance found two usability defects fixed in Flutter descendant
  `71ecb9a7803dd6a07e7c1f1aefe3999a087c4235`: stock-shortage Plan rows with a
  valid BOM can queue a draft so the operator can select an alternative; missing
  source warehouse remains blocked. Bases hides original-BOM capacity while an
  alternative is selected, restoring it on reset. Production actions still
  require valid selections and sufficient consolidated stock. Plan/Base tests
  passed 27/27, focused inventory/manufacturing 89/89, analysis clean.
- Backend 705bc5d CI 34008481365 passed; staging migration/schema (185 fields,
  54 doctypes), exact deployed heads, HTTP 200 and 22 health checks passed per
  the sole release owner. Current-time staging lifecycle retest then PASSED:
  cancel returned chosen stock; finish chosen -1 Kg/-20 value, finished +1/+20,
  original trace retained; Stock Entry 20/20 and shared-account GL zero/zero;
  overlapping basket required 6/available 4/missing 2. All eleven cleanup counts
  zero. Root inspected `staging-brand-proof-final.log`; inventory backend staging
  accepted. Final 71 web UI also passed: Plan shortage draft Add, Batch brand
  choices/rollup and remaining-stock action gates, Bases alternative cost and
  original-capacity hide/reset. All own inventory drafts cleared without posting.
- Combined B2B browser acceptance then found nonprimary branch selection invoked
  ERPNext Customer hooks and nested Contact.save without the rep's permission.
  Backend descendant `85d9e3554077233b7ab7118d2220fad57f47ffb4` preserves shared
  Customer/Contact/phone/primary identity and existing Billing Address flags for
  nonprimary branch work. Local real-role address-save tests 7/7 passed, cleanup
  all zero, both reviews clear. This customer-only delta requires B2B staging
  role/UI acceptance; production rollout remains pending as of this entry.

Scratch evidence/scripts: `C:/ERPNext/.scratch/inventory-mixed-uom/`.
Bench console probe wrappers use encoded `exec(..., globals())`; helper globals
otherwise fail under IPython. Do not treat harness failures as runtime evidence.

## Final combined release evidence

- Flutter `fe5e0c1` keeps B2B policy discount and shipping semantics server-owned.
  Staging web release `staging-v1.0.0+479-fe5e0c1` matched SHA256
  `8cee2a789b6b83367332b7d6941aad9bbaee1a6e1242bd9a79a3dd9bd49bebc2`;
  staging Android run 34033345253 published Stable Patch 1 on base
  `1.0.0-staging+477`.
- Backend descendant `37e25a5` gives B2B Sales Rep read-only Address DocPerm and
  narrows document/list access to a direct Dynamic Link whose Customer is readable
  by the same actor. Foreign and unlinked Addresses remain denied.
- Backend descendants `43afbd8`, `6fd1bc6`, `cccc0fc` and final `da09101`
  preserve Jarz-resolved customer/category rates through native Sales Invoice
  validation. The final correction prefers the client base `price_list_rate`
  over an effective zero `rate`; customer/list/category lookups still take
  precedence. CI 34038148970 passed logic and read-only GL integrity.
- Production release evidence is in
  `C:/ERPNext/.scratch/combined-release/production-fe5-release-evidence.log`.
  Final staging invoice evidence comes from the `sample` action in
  `C:/ERPNext/.scratch/b2b-existing-customer/invoke_stage_ui_fixture.ps1`.
