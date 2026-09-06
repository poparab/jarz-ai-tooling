# B2B existing-customer ordering — 2026-09-06

## Current release

The existing-Customer and delivery-branch B2B flow is complete on staging and
production. Final backend is
`da09101cf7917b393fc227c244571744c3c8f143`; final Flutter/web/mobile is
`fe5e0c15352b589342feb55f93b2a63cb4ea3add`.

Production Android is build 479, Shorebird `1.0.0+479`, published to Firebase
and the staff download page with update floor/latest 479/479. Production web
`main.dart.js` SHA256 is
`f7fd4bd74aed00906c070a808837f134dd12c7f2715698fee9801e322b49b62e`.
The external B2B reload/resume route is `/pos/#/pos?mode=b2b_order`.

## Supported behavior

- A Lead can link to an existing ERPNext Customer without creating a duplicate.
  Multiple Leads may represent branches of the same Customer.
- The operator explicitly selects a linked shipping branch. A branch requires a
  valid delivery territory and that territory's mapped POS Profile. Add/edit
  supports branch label, phone and location maintenance.
- Nonprimary B2B branch selection preserves the shared Customer and Contact,
  primary phone, primary Address and existing Billing classification. New B2B
  branches are Shipping Addresses and are not made primary.
- The selected Customer, branch, territory, profile, order purpose, commercial
  policy, reason and prices persist in the B2B draft and survive hash-route reload.
  Retail and B2B drafts remain separate.
- The server returns one validated B2B pricing context for the selected profile,
  Customer and supported purpose. Product and bundle catalogs revalidate that
  context. A nonmanager B2B rep cannot use an unassigned profile, inaccessible
  Customer, unsupported purpose, arbitrary policy or mismatched price list.
- An empty POS-profile result shows an actionable localized state with Retry and
  a route back to B2B. A failed binding stops after one attempt; explicit Retry
  clears the error and tries again.

## Backend permission and pricing boundaries

- `85d9e3554077233b7ab7118d2220fad57f47ffb4` stopped nonprimary B2B branch
  selection from rewriting Customer/Contact identity and Billing flags.
- `37e25a5e6144fe1b3ac74ce4c2064f11d0c9f8e5` added Address read access for
  B2B Sales Rep, narrowed by document and query hooks to a direct Dynamic Link
  whose Customer is readable by the same actor. It does not grant Address write,
  delete, foreign-Customer or unlinked-Address access.
- `92086d3ac1e7f4e484468015468d586ca75bb7ef` added the validated B2B pricing
  context and contextual product/bundle catalogs.
- `43afbd8`, `6fd1bc6`, `cccc0fc` and final `da09101` preserve the client base
  `price_list_rate` and Jarz-resolved customer/list/category pricing through
  native Sales Invoice defaults, insert, reload and submit. An effective
  discounted `rate=0` no longer discards a supplied positive base list rate.

## Verification evidence

- Staging UI linked disposable Leads to one existing disposable Customer,
  selected valid branches, rejected an unresolved branch, chose the mapped
  profile, and preserved Sample purpose, reason and zero totals after an exact
  hash-route reload. No UI test order was submitted.
- A final B2B-only rollback checkout used the client-equivalent Sample payload.
  It preserved base `price_list_rate=120`, applied 100% policy discount, waived
  shipping, and submitted a zero-total Sales Invoice. The blocked-commit rollback
  left zero temporary user/customer/address/invoice/GL/SLE/payment/courier residue.
- CI `34038148970` passed the final backend logic and read-only GL integrity.
  Production health, deployed pins, web hash, Android artifact, Firebase release,
  staff download and update floor were verified after rollout.
- Disposable staging Users, Customers, Leads, Addresses, Contacts, POS Profile
  memberships and drafts were removed. Read-only ILO grouping had the identical
  canonical checksum before and after testing.

## Live-data invariant

The actual ILO Lead accounts remain unlinked. Release work did not mutate the
real ILO Customer, Leads, Addresses, Contacts or historical grouping. The
released workflow lets an authorized operator link the existing Customer when
the business decides to do so. Read-only grouping may present physical branches;
it never merges or deletes the underlying Address records.

Scratch release evidence is under
`C:/ERPNext/.scratch/b2b-existing-customer/` and
`C:/ERPNext/.scratch/combined-release/`.
