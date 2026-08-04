---
description: "Use when: editing WooCommerce integration Python files, sync services, webhooks, order processing"
applyTo: "**/jarz_woocommerce_integration/**/*.py"
---

# WooCommerce Integration Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- The only valid source-change path is: local edit -> commit -> push to GitHub -> pull/deploy on staging -> pull/deploy on production.
- Do not leave task-relevant WooCommerce sync changes only in local files or on servers.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## ISOLATION (CRITICAL)
- This app is **COMPLETELY INDEPENDENT** from `jarz_pos`
- NEVER import from `jarz_pos`
- NEVER reference `jarz_pos` internal functions or modules
- Only use standard Frappe/ERPNext APIs (frappe.get_doc, frappe.new_doc, etc.)

## Sync Patterns
- All sync operations MUST be idempotent — safe to re-run
- Check `frappe.db.exists()` before creating records
- Long-running jobs MUST be enqueued: `frappe.enqueue()`

## Bundle Discount Logic (CRITICAL — DO NOT BREAK)
- Parent bundle rows: `discount_percentage = 100`
- Child bundle items: keep `price_list_rate` + `discount_percentage`
- Total = sum of child rates only

## Custom Fields
- `Sales Invoice.woo_order_id` — Links invoice to WooCommerce order
- `Territory.pos_profile` — Required for territory mapping
