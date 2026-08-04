---
name: erpnext-accounting
description: "Use when: debugging GL entries, payment entries, journal entries, settlement issues, freight accounting, courier outstanding, invoice accounting, POS payment reconciliation."
---

# ERPNext Accounting Patterns

## When to Use
- Debugging GL Entry mismatches
- Tracing payment entries linked to invoices
- Understanding settlement journal entries
- Verifying freight and courier accounting
- POS payment reconciliation

## GL Entry Fundamentals

Every accounting transaction creates GL Entries following double-entry:
- **Debit** = asset increase or expense
- **Credit** = liability increase or income

See [GL Entry patterns](./references/gl-entry-patterns.md) for query patterns and common scenarios.
See [Payment & Settlement](./references/payment-settlement.md) for settlement-specific patterns.

## Jarz POS Account Map

| Account | Purpose | Normal Balance |
|---------|---------|---------------|
| Debtors - J | Customer receivables | Debit |
| Nasr city - J | POS Cash account | Debit |
| Courier Outstanding - J | Courier receivables | Debit |
| Freight and Forwarding Charges - J | Freight expense | Debit |
| Creditors - J | Payables / settlement | Credit |
| Sales - J | Revenue | Credit |
| Stock In Hand - J | Inventory | Debit |
| Cost of Goods Sold - J | COGS | Debit |

## Key Rules

1. Settlement JE debits "Creditors" (NOT "Freight")
2. Freight JE (created during OFD) debits "Freight and Forwarding Charges"
3. Sales Partner invoices may skip SLE (partner handles fulfillment)
4. Use GL Entry `against_voucher` to find linked PEs/JEs (not child doctypes — 403 error)
