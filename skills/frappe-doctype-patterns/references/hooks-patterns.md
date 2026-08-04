# Frappe DocType Hooks Patterns

## DocType Python Hooks

```python
import frappe
from frappe import _
from frappe.model.document import Document

class MyDocType(Document):
    def validate(self):
        """Runs before save (both insert and update). Use for validation."""
        if not self.field_name:
            frappe.throw(_("Field Name is required"))

    def before_save(self):
        """Runs before save, after validate. Use for computed fields."""
        self.full_name = f"{self.first_name} {self.last_name}"

    def after_insert(self):
        """Runs after first save only. Use for one-time setup."""
        self.create_related_document()

    def on_update(self):
        """Runs after every save. Use for side effects."""
        self.notify_related_parties()

    def on_submit(self):
        """Runs when document is submitted (if submittable)."""
        self.create_accounting_entries()

    def on_cancel(self):
        """Runs when submitted document is cancelled."""
        self.reverse_accounting_entries()

    def on_trash(self):
        """Runs before document is deleted."""
        self.cleanup_related_data()
```

## hooks.py Registration

For app-level hooks (not DocType-specific), register in `hooks.py`:

```python
# Document events for OTHER DocTypes
doc_events = {
    "Sales Invoice": {
        "on_submit": "jarz_pos.api.invoices.on_invoice_submit",
        "validate": "jarz_pos.api.invoices.validate_invoice",
    }
}

# Scheduled tasks
scheduler_events = {
    "daily": [
        "jarz_pos.api.maintenance.daily_cleanup"
    ],
    "hourly": [
        "jarz_pos.api.maintenance.hourly_check"
    ]
}

# Override whitelisted methods
override_whitelisted_methods = {
    "original.module.method": "jarz_pos.api.module.override_method"
}

# Fixtures (exported DocType records)
fixtures = [
    {"dt": "Custom Field", "filters": [["module", "=", "Jarz Pos"]]},
    {"dt": "Property Setter", "filters": [["module", "=", "Jarz Pos"]]}
]
```

## Common Patterns

### Permission Check in Hooks
```python
def validate(self):
    if not frappe.has_permission("DocType", "write"):
        frappe.throw(_("Insufficient permissions"))
```

### Linking Documents
```python
def on_submit(self):
    pe = frappe.new_doc("Payment Entry")
    pe.payment_type = "Receive"
    pe.party_type = "Customer"
    pe.party = self.customer
    pe.references = [{"reference_doctype": "Sales Invoice", "reference_name": self.name}]
    pe.insert()
    pe.submit()
```

### Safe Database Operations
```python
# Prefer get_doc/get_list over raw SQL
doc = frappe.get_doc("DocType", name)
docs = frappe.get_list("DocType", filters={"field": "value"}, fields=["name", "field"])

# When raw SQL is needed, use parameterized queries
result = frappe.db.sql("""
    SELECT name FROM `tabSales Invoice`
    WHERE customer = %s AND docstatus = 1
""", (customer_name,), as_dict=True)
```
