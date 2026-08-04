# DocType JSON Schema Reference

## Minimal DocType JSON

```json
{
  "actions": [],
  "creation": "2024-01-01 00:00:00.000000",
  "doctype": "DocType",
  "engine": "InnoDB",
  "field_order": ["field1", "field2"],
  "fields": [
    {
      "fieldname": "field1",
      "fieldtype": "Data",
      "label": "Field One",
      "reqd": 1,
      "unique": 0,
      "in_list_view": 1,
      "in_standard_filter": 1
    }
  ],
  "links": [],
  "modified": "2024-01-01 00:00:00.000000",
  "modified_by": "Administrator",
  "module": "Jarz Pos",
  "name": "My DocType",
  "naming_rule": "By fieldname",
  "autoname": "field:field1",
  "owner": "Administrator",
  "permissions": [
    {
      "create": 1,
      "delete": 1,
      "email": 1,
      "export": 1,
      "print": 1,
      "read": 1,
      "report": 1,
      "role": "System Manager",
      "share": 1,
      "write": 1
    }
  ],
  "sort_field": "modified",
  "sort_order": "DESC"
}
```

## Field Definition

| Property | Type | Description |
|----------|------|-------------|
| `fieldname` | string | Snake_case internal name |
| `fieldtype` | string | Data, Link, Select, Int, Currency, Check, Table, etc. |
| `label` | string | Human-readable label |
| `reqd` | 0/1 | Required field |
| `unique` | 0/1 | Unique constraint |
| `options` | string | Link target / Select options / Table child DocType |
| `default` | string | Default value |
| `in_list_view` | 0/1 | Show in list view |
| `in_standard_filter` | 0/1 | Show in filters |
| `hidden` | 0/1 | Hidden field |
| `read_only` | 0/1 | Read-only field |
| `depends_on` | string | Conditional visibility (e.g., `eval:doc.status=="Active"`) |
| `length` | int | Max chars for `Data` fields (DB column width). Default 140, **hard max 1000**. |

## Field length & long strings (GOTCHA)

A `Data` field maps to `VARCHAR(140)` by default. Writing a longer value throws
`Data too long for column` at `doc.insert()`/`save()`. In a whitelisted API that wraps
the write in `try/except ... frappe.throw()`, this surfaces to the client as **HTTP 417**.

Rules:
- `Data` field max settable `length` is **1000** (Frappe's `frappe/database/schema.py`
  rejects anything higher with `ValidationError: Length of <field> should be between 1 and 1000`).
- For values that may exceed ~1000 chars (URLs from web-push endpoints, tokens, JSON
  blobs, free text), do **not** use `Data` — use `Small Text`, `Text`, or `Long Text`,
  which map to `TEXT`/`LONGTEXT` and have no 1000-char cap.
- Changing `length` (or fieldtype) requires `bench migrate` to run the `ALTER TABLE`;
  the JSON change alone does nothing until migration runs on each environment.

Example — a web-push endpoint URL (200–260+ chars) needs at least:
```json
{ "fieldname": "endpoint", "fieldtype": "Data", "length": 1000, "read_only": 1 }
```

## Naming Rules

| Rule | autoname | Example |
|------|----------|---------|
| By fieldname | `field:{fieldname}` | `field:city_name` |
| Hash | `hash` | Random hash |
| Naming series | `naming_series:` | `TRIP-.####` |
| Format | `format:{prefix}-{field}` | `format:COR-{courier_name}` |
| Prompt | `Prompt` | User enters name |

## Child Table DocType

Child tables have `istable: 1` and `parenttype` set:
```json
{
  "doctype": "DocType",
  "istable": 1,
  "name": "Delivery Trip Invoice",
  "module": "Jarz Pos",
  "fields": [
    {
      "fieldname": "invoice",
      "fieldtype": "Link",
      "label": "Invoice",
      "options": "Sales Invoice",
      "in_list_view": 1
    }
  ]
}
```

## Permissions

```json
{
  "role": "Role Name",
  "read": 1,
  "write": 1,
  "create": 1,
  "delete": 1,
  "submit": 0,
  "cancel": 0,
  "amend": 0
}
```

Common roles: `System Manager`, `Sales User`, `Stock User`, `Accounts User`
