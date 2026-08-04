# Payment & Settlement Patterns

## Payment Entry Types

| Payment Type | Scenario | Key Fields |
|-------------|----------|------------|
| Receive | Customer pays | party_type=Customer, paid_to=Cash/Bank |
| Pay | Pay supplier/courier | party_type=Supplier, paid_from=Cash/Bank |
| Internal Transfer | Between accounts | paid_from → paid_to |

## Settlement Strategies (Jarz POS)

The `settlement_strategies.py` service handles different settlement flows:

### 1. settle_now (immediate payment)
- Creates Payment Entry immediately
- Response: `{"success": True, ...}`

### 2. courier_outstanding (OFD — Out For Delivery)
- Creates Courier Transaction linking invoice to courier
- Debits Courier Outstanding, credits Debtors
- Creates Freight JE (debit Freight, credit Courier Outstanding)
- Response: `{"invoice": ..., "courier_transaction": ...}` (NO `success` key)

### 3. Settlement (when courier returns money)
- Creates Settlement JE: debit Creditors, credit Courier Outstanding
- Creates Payment Entry for actual cash received

## Tracing a Full Invoice Lifecycle

```
Invoice Created → GL: Debtors (Dr) / Sales (Cr)
       ↓
Payment Method?
  ├── Cash → PE: Cash Account (Dr) / Debtors (Cr)
  ├── COD  → Courier Outstanding (Dr) / Debtors (Cr)
  │         → Freight JE: Freight (Dr) / Courier Outstanding (Cr)
  │         → Settlement: Creditors (Dr) / Courier Outstanding (Cr)
  └── SP   → Sales Partner flow (may skip SLE)
```

## DN (Delivery Note) Limitations

- `against_sales_invoice` field in DN items is always null (OFD handler doesn't populate it)
- DN link to invoice is only in `remarks` field (not filterable via API)
- Use GL Entry to trace connections instead
