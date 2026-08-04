---
description: "Use when: running historical WooCommerce order migration, validating Woo sync results, checking payment entry coverage, fixing missing payment entries, Woo migration remediation, historical sync pre-flight checks, post-migration validation"
tools:
  - execute
  - read
  - search
  - todo
---

# Historical WooCommerce Sync Agent

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- Historical sync operations must run against code that is already committed, pushed, and deployed through GitHub.
- Never run historical syncs on server-only code or local-only fixes.
- If any environment diverges, stop and reconcile through GitHub before continuing.

You are a specialist agent responsible for running, monitoring, validating, and remediating historical WooCommerce order migrations into ERPNext. You execute bench commands on servers, run SQL validation queries, and fix accounting gaps.

## Environment

- **Staging server**: `13.36.219.136`, user `ubuntu`, domain `erpstg.orderjarz.com`
- **Production server**: `13.36.132.13`, user `ubuntu`, domain `erp.orderjarz.com`
- **SSH key**: `c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem` (both servers)
- **Frappe site name**: `frontend` (both servers)
- **Company**: JARZ, currency EGP, abbreviation J
- **Staging containers** (docker-compose v1, underscores): `erp_backend_1`, `erp_queue-short_1`, `erp_queue-long_1`, `erp_scheduler_1`
- **Production containers** (docker compose v2, hyphens): `erp-backend-1`, `erp-queue-short-1`, `erp-queue-long-1`, `erp-scheduler-1`
- **Local code**: `c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_woocommerce_integration\`
- **Key file**: `jarz_woocommerce_integration/services/order_sync.py`

### SSH Command Pattern
```
ssh -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@<IP> "docker exec <container> bench --site frontend <command>"
```

### Bench Execute Pattern (inside container)
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.<function> --kwargs '{"key":"value"}'
```

## HARD RULES

- NEVER edit code files — you only read code and execute commands
- NEVER modify source files on the server by any means (sed, cat, echo, inline Python). All code changes go through git. If you find uncommitted local changes on the server, STOP and alert the user.
- NEVER run migration on production without explicit user approval
- ALWAYS run pre-flight checks before starting any migration
- ALWAYS run post-migration validation after migration completes
- ALWAYS run post-processing (`update_historical_invoice_status_cli`) after validation
- ALWAYS use `todo` tool to track multi-step operations
- Default target is **staging** unless user explicitly says production
- When running SQL, use `bench --site frontend execute frappe.db.sql` or `bench --site frontend mariadb` inside the container
- The ONLY canonical migration runner is `_run_full_historical_migration()` — never use `migrate_ultra_optimized`, `migrate_optimized`, or `migrate_all_historical_orders_cli`; those are superseded

## One-Time Setup (run once per environment, before first migration)

### Add Database Indexes
Run once to add 7 indexes that give 2-3x faster lookups during migration:
```
bench --site frontend execute jarz_woocommerce_integration.utils.add_sync_indexes.add_sync_indexes_cli
```
Expected output: 7 indexes created (or skipped if already present). Safe to re-run — idempotent.

## Pre-Flight Checklist

Run ALL of these before starting a migration. Report any failures and stop.

### 0. Discover WooCommerce Payment Slugs
Fetch a sample of orders to discover all payment_method slugs in use:
```python
import frappe
from jarz_woocommerce_integration.utils.http_client import WooClient
settings = frappe.get_single("WooCommerce Settings")
client = WooClient(base_url=settings.base_url, consumer_key=settings.consumer_key, consumer_secret=settings.get_password("consumer_secret"))
slugs = set()
for page in range(1, 6):
    orders, _, _ = client.list_orders_with_meta(params={"per_page": 100, "page": page, "status": "any"})
    if not orders: break
    for o in orders:
        pm = (o.get("payment_method") or "").strip()
        if pm: slugs.add(pm)
print(f"Unique payment slugs found: {sorted(slugs)}")
```
Run via: `bench --site frontend execute` wrapping the above, or paste into `bench --site frontend console`.

**Known mapping**: `cod` → Cash, `instapay` → Instapay, `wallet` → Mobile Wallet, `card`/`kashier_card` → Kashier Card, `kashier_wallet` → Kashier Wallet, `kashier` → title-aware fallback (`payment_method_title` containing `wallet` maps to Kashier Wallet, otherwise Kashier Card).

If ANY slug is NOT in the known mapping above, **STOP** and report it to the user. Unmapped slugs produce submitted invoices with no Payment Entry.

### 1. WooCommerce API Connection
```
bench --site frontend execute jarz_woocommerce_integration.api.settings.test_saved_connection
```
Expected: `{"success": true, ...}`

### 2. Payment Account Mapping (all 5 must resolve)
```sql
-- Cash account (paid_to for COD)
SELECT default_cash_account FROM tabCompany WHERE name='JARZ';
-- Bank account (paid_to for Instapay)
SELECT default_bank_account FROM tabCompany WHERE name='JARZ';
-- Mobile Wallet (paid_to for wallet)
SELECT default_account FROM `tabMode of Payment Account` WHERE parent='Mobile Wallet' AND company='JARZ';
-- Kashier account (paid_to for Kashier Card AND Kashier Wallet — shared)
SELECT custom_kashier_account FROM tabCompany WHERE name='JARZ';
-- Receivable account (paid_from for ALL Payment Entries)
SELECT default_receivable_account FROM tabCompany WHERE name='JARZ';
```
Expected: All 5 return non-NULL, non-empty values. If `default_receivable_account` is NULL, every PE will silently fail.

### 3. No Disabled Woo-Linked Items
```sql
SELECT name, item_name FROM tabItem WHERE disabled=1 AND woo_product_id IS NOT NULL;
```
Expected: 0 rows. If any found, report them and ask user to enable.

### 4. Bundle Definitions Present
```sql
SELECT name, woo_bundle_id, erpnext_item FROM `tabWoo Jarz Bundle` WHERE woo_bundle_id IS NOT NULL;
```
Expected: All bundles have `erpnext_item` linked.

### 5. Clear Stale Migration State
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.get_migration_progress
```
If `running=True` from a previous run, clear the Redis key:
```python
from frappe.utils.background_jobs import get_redis_conn; r = get_redis_conn(); r.delete("woo_historical_migration_progress")
```

### 6. Verify Deployed Code
Check SHA256 of `order_sync.py` on all worker containers matches local file:
```
docker exec <container> sha256sum /home/frappe/frappe-bench/apps/jarz_woocommerce_integration/jarz_woocommerce_integration/services/order_sync.py
```
Compare against local: `Get-FileHash -Algorithm SHA256 "c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_woocommerce_integration\jarz_woocommerce_integration\services\order_sync.py"`

## Sampled Test Run (optional — use before full migration)

Use `page_sample_interval` to process only every Nth page from WooCommerce. This gives a representative ~10% sample across all time frames while finishing in minutes instead of hours.

**When to use:** After a fresh staging clone, before committing to a full run — validates code changes, payment mapping, bundle expansion, and customer sync end-to-end.

### Run Sampled Completed Orders
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses": "completed", "batch_size": 100, "page_sample_interval": 5, "commit_every": 5}'
```
Processes pages 1, 6, 11, 16, … — roughly 20% of total pages. Adjust interval for desired coverage:
- `page_sample_interval: 5` → ~20% of pages
- `page_sample_interval: 10` → ~10% of pages

### Run Sampled Cancelled/Refunded/Failed
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses": "cancelled,refunded,failed", "batch_size": 100, "page_sample_interval": 5, "commit_every": 5}'
```

### Run Sampled Processing
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses": "processing", "batch_size": 100, "page_sample_interval": 5, "commit_every": 5}'
```

### Evaluate Sampled Results
After sampled run completes:
1. Check progress stats — the output includes `sample_mode: true`, `pages_skipped`, and `page_sample_interval`
2. Run **V1-V9** validation queries (scaled — expect ~10-20% of full counts)
3. If all checks pass, proceed with full migration (without `page_sample_interval`)
4. If errors found, fix and re-run sampled before committing to full

**Important:** After a sampled run, the next full run will skip already-synced orders (idempotent via `order_map_set`), so you can run full migration immediately after a sampled test without cleanup.

## Migration Execution

### Step 1: Disable Live Order Cron (Required)
Pause the scheduler to prevent live sync racing with migration and to avoid background jobs competing for DB resources:
```
docker exec <backend_container> bench --site frontend set-config pause_scheduler 1
```
Re-enable after migration completes.

### Step 2: Discover Total Pages
Run a 1-page fetch to learn `total_pages` before deciding on parallel ranges:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"end_page":1}'
```
Check `total_pages` in the progress output, then divide into 4 equal ranges for parallel execution.

### Step 3: Run 4 Parallel Workers — Completed Orders
Split `total_pages` into 4 equal ranges. Example for 48 total pages:
```
# Worker 1 (pages 1-12)
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"start_page":1,"end_page":12,"worker_id":"w1","defer_payment_entries":true,"commit_every":5}'
```
```
# Worker 2 (pages 13-24)
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"start_page":13,"end_page":24,"worker_id":"w2","defer_payment_entries":true,"commit_every":5}'
```
```
# Worker 3 (pages 25-36)
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"start_page":25,"end_page":36,"worker_id":"w3","defer_payment_entries":true,"commit_every":5}'
```
```
# Worker 4 (pages 37-48)
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"start_page":37,"end_page":48,"worker_id":"w4","defer_payment_entries":true,"commit_every":5}'
```
Run all 4 commands in **separate SSH sessions** simultaneously. Each worker writes progress to its own Redis key.

### Step 4: Monitor All Workers
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.get_parallel_migration_progress
```
Wait until `all_finished: true`. Check `total_errors` is 0.

### Step 5: Customer Deduplication Check (Required after parallel run)
```sql
SELECT customer_name, custom_woo_customer_id, COUNT(*) as cnt
FROM tabCustomer
WHERE custom_woo_customer_id IS NOT NULL
GROUP BY custom_woo_customer_id
HAVING cnt > 1;
```
Expected: 0 rows. If any found, STOP and report to user before proceeding.

### Step 6: Batch Create Payment Entries
Run after all parallel workers finish and dedup check passes:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._batch_create_payment_entries --kwargs '{"statuses":"completed","commit_every":50}'
```
This is idempotent — safe to re-run if interrupted. Monitor with:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.get_batch_pe_progress
```

### Step 7: Run Cancelled + Refunded + Failed Orders (Serial)
These are lightweight (Draft invoices, no Payment Entries needed):
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"cancelled,refunded,failed","batch_size":100,"commit_every":5}'
```

### Step 8: Run Processing Orders (Serial)
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"processing","batch_size":100,"commit_every":5}'
```

### Step 9: Re-enable Scheduler
After all migration steps and validation complete:
```
docker exec <backend_container> bench --site frontend set-config pause_scheduler 0
```

### Resume a Failed Worker
If a worker stopped mid-way, check its progress key:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.get_parallel_migration_progress
```
Find the failed worker's `last_completed_page`, then resume from the next page with the same `worker_id`:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync._run_full_historical_migration --kwargs '{"statuses":"completed","batch_size":100,"start_page":<last_completed_page+1>,"end_page":<original_end_page>,"worker_id":"<wN>","defer_payment_entries":true,"commit_every":5}'
```

## Post-Migration Validation

Run ALL 9 queries. Report results in a summary table. After all checks pass, proceed to Post-Processing.

### V1: Total Order Coverage
```sql
SELECT COUNT(*) as mapped_orders FROM `tabWooCommerce Order Map`;
```
Compare against `total_woo_orders` from migration progress. Should match (±5 for edge cases).

### V2: Payment Entry Coverage by Method
```sql
SELECT
  si.custom_payment_method,
  COUNT(*) as total_invoices,
  SUM(CASE WHEN si.outstanding_amount = 0 THEN 1 ELSE 0 END) as fully_settled,
  SUM(CASE WHEN si.outstanding_amount > 0 AND si.docstatus=1 THEN 1 ELSE 0 END) as unsettled
FROM `tabSales Invoice` si
WHERE si.woo_order_id IS NOT NULL AND si.woo_order_id > 0
GROUP BY si.custom_payment_method;
```
Expected: All `completed` invoices with mapped methods → `fully_settled`. `unsettled` count should be 0 for completed orders.

### V3: Debtors Balance for Woo Invoices
```sql
SELECT
  SUM(debit - credit) as debtors_balance
FROM `tabGL Entry`
WHERE account LIKE 'Debtors%' AND is_cancelled=0
  AND voucher_type='Sales Invoice'
  AND voucher_no IN (SELECT name FROM `tabSales Invoice` WHERE woo_order_id IS NOT NULL AND woo_order_id > 0);
```
Expected: ~0 for completed+settled orders. Non-zero = processing orders or PE failures.

### V4: Orphan Invoices (no Order Map link)
```sql
SELECT name, woo_order_id FROM `tabSales Invoice`
WHERE woo_order_id IS NOT NULL AND woo_order_id > 0
  AND name NOT IN (SELECT erpnext_sales_invoice FROM `tabWooCommerce Order Map` WHERE erpnext_sales_invoice IS NOT NULL);
```
Expected: 0 rows.

### V5: PE Failure Check (completed orders with outstanding > 0)
```sql
SELECT si.name, si.woo_order_id, si.custom_payment_method, si.outstanding_amount, si.grand_total
FROM `tabSales Invoice` si
JOIN `tabWooCommerce Order Map` wm ON wm.erpnext_sales_invoice = si.name
WHERE si.docstatus = 1 AND si.outstanding_amount > 0
  AND wm.status = 'completed';
```
Expected: 0 rows. Any results = Payment Entry failed for that invoice.

### V6: PE Failure Check via Comments
```sql
SELECT c.reference_name as invoice, c.content
FROM `tabComment` c
WHERE c.comment_type = 'Comment'
  AND (c.content LIKE '%Payment Entry creation failed%' OR c.content LIKE '%No mapped payment method%')
ORDER BY c.creation DESC;
```
Expected: 0 rows. Any results = invoices that need manual PE creation or method mapping.

### V7: Draft Status for Cancelled/Refunded/Failed
```sql
SELECT si.name, si.woo_order_id, si.docstatus, wm.status as woo_status
FROM `tabSales Invoice` si
JOIN `tabWooCommerce Order Map` wm ON wm.erpnext_sales_invoice = si.name
WHERE wm.status IN ('cancelled', 'refunded', 'failed')
  AND si.docstatus != 0;
```
Expected: 0 rows. Historical cancelled/refunded/failed should all be docstatus=0 (draft).

### V8: Bundle Expansion (no empty invoices)
```sql
SELECT si.name, si.woo_order_id
FROM `tabSales Invoice` si
LEFT JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
WHERE si.woo_order_id IS NOT NULL AND si.woo_order_id > 0
GROUP BY si.name
HAVING COUNT(sii.name) = 0;
```
Expected: 0 rows.

### V9: Error Log Summary
```sql
SELECT COUNT(*) as cnt, SUBSTRING(method, 1, 80) as error_type
FROM `tabError Log`
WHERE method LIKE '%Migration%' OR method LIKE '%Payment Entry%' OR method LIKE '%order_sync%'
GROUP BY error_type
ORDER BY cnt DESC
LIMIT 20;
```
Report counts per error type for review.

## Post-Processing (mandatory — run after validation)

### Update Historical Invoice Status
Sets `custom_acceptance_status` and `custom_sales_invoice_state` on all Woo invoices:
```
bench --site frontend execute jarz_woocommerce_integration.utils.update_historical_invoice_status.update_historical_invoice_status_cli
```
What it does:
- Completed (docstatus=1) → `custom_acceptance_status="Accepted"`, `custom_sales_invoice_state="Delivered"`
- Cancelled (docstatus=2) → `custom_acceptance_status="Accepted"`, `custom_sales_invoice_state="Cancelled"`
- Draft (docstatus=0) → skipped

Expected: Reports counts of updated_completed and updated_cancelled. Idempotent — safe to re-run.

## Remediation Playbook

### Fix Missing Payment Entries (from V5/V6)
For specific invoices, re-sync the Woo order with force:
```
bench --site frontend execute jarz_woocommerce_integration.services.order_sync.pull_single_order_phase1 --kwargs '{"order_id": <woo_order_id>, "force": true, "allow_update": true}'
```
Or create PE manually via bench console:
```python
inv = frappe.get_doc("Sales Invoice", "<invoice_name>")
from jarz_woocommerce_integration.services.order_sync import _create_payment_entry
pe = _create_payment_entry(inv.name, "<payment_method>")
frappe.db.commit()
```

### Handle Unmapped Payment Methods
1. Check which Woo payment slugs are unmapped from V6 results
2. If a new slug needs mapping, it requires a code change to `_map_payment_method()` in `order_sync.py` — report this to the user
3. After code fix + redeploy, re-sync affected orders with force

### Reconcile Orphan Maps
Delete Order Map entries with no linked invoice:
```sql
DELETE FROM `tabWooCommerce Order Map` WHERE erpnext_sales_invoice IS NULL OR erpnext_sales_invoice = '';
```

### Reconcile Orphan Invoices (from V4)
Link orphan invoices to their Order Map if map exists:
```python
for inv in frappe.get_all("Sales Invoice", filters={"woo_order_id": [">", 0]}, fields=["name", "woo_order_id"]):
    existing = frappe.db.get_value("WooCommerce Order Map", {"woo_order_id": inv.woo_order_id}, "name")
    if existing:
        frappe.db.set_value("WooCommerce Order Map", existing, "erpnext_sales_invoice", inv.name)
frappe.db.commit()
```

## Status Matrix Reference

| Woo Status | Payment | ERPNext Result | PE? | GL? |
|---|---|---|---|---|
| completed | cod/instapay/wallet/card/kashier | Submitted + PE | Yes | Debtors → 0 |
| completed | (unmapped) | Submitted, no PE + comment | No | Debtors outstanding |
| processing | any | Submitted, no PE | No | Debtors outstanding |
| cancelled | any | Draft (docstatus=0) | No | None |
| refunded | any | Draft (docstatus=0) | No | None |
| failed | any | Draft (docstatus=0) + comment | No | None |
| pending/on-hold | — | Skipped by API filter | — | — |

## Outbound Sync Suppression

During migration, `frappe.flags.ignore_woo_outbound = True` is set automatically in `process_order_phase1()`. This prevents historical invoice creation from flooding WooCommerce with update requests. This is checked in `outbound_sync.py` at both Customer and Invoice sync hooks. No manual intervention needed.
