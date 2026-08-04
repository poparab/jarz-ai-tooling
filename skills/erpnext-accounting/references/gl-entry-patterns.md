# GL Entry Query Patterns

## Find All GL Entries for a Voucher

```python
entries = frappe.get_all("GL Entry",
    filters={"voucher_no": "SINV-00XXX"},
    fields=["account", "debit", "credit", "against", "against_voucher", "voucher_type", "remarks"],
    order_by="creation"
)
```

## Find Payment Entries Linked to an Invoice

```python
# Via GL Entry (preferred — avoids child doctype 403)
linked = frappe.get_all("GL Entry",
    filters={
        "against_voucher": "SINV-00XXX",
        "voucher_type": "Payment Entry"
    },
    fields=["voucher_no", "account", "debit", "credit"]
)
```

## Find Journal Entries Linked to an Invoice

```python
linked_jes = frappe.get_all("GL Entry",
    filters={
        "against_voucher": "SINV-00XXX",
        "voucher_type": "Journal Entry"
    },
    fields=["voucher_no", "account", "debit", "credit"]
)
```

## Verify Account Balances

```python
from erpnext.accounts.utils import get_balance_on
balance = get_balance_on(account="Debtors - J", date="2024-12-31")
```

## Common GL Patterns

### Sales Invoice (Submitted)
| Account | Debit | Credit |
|---------|-------|--------|
| Debtors - J | Invoice Total | |
| Sales - J | | Net Amount |
| Tax Account | | Tax Amount |
| Stock In Hand - J | | Item Cost |
| COGS - J | Item Cost | |

### POS Cash Payment
| Account | Debit | Credit |
|---------|-------|--------|
| Nasr city - J (Cash) | Amount | |
| Debtors - J | | Amount |

### COD / Courier Outstanding
| Account | Debit | Credit |
|---------|-------|--------|
| Courier Outstanding - J | Amount | |
| Debtors - J | | Amount |

### Freight JE (during OFD)
| Account | Debit | Credit |
|---------|-------|--------|
| Freight and Forwarding Charges - J | Fee | |
| Courier Outstanding - J | | Fee |

### Settlement JE (courier settles)
| Account | Debit | Credit |
|---------|-------|--------|
| Creditors - J | Amount | |
| Courier Outstanding - J | | Amount |
