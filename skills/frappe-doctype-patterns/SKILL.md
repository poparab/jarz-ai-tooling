---
name: frappe-doctype-patterns
description: "Use when: creating Frappe DocTypes, modifying DocType schemas, adding fields, child tables, hooks, fixtures, permissions. Covers DocType JSON structure, Python hooks, and naming rules."
---

# Frappe DocType Patterns

## When to Use
- Creating a new DocType
- Modifying an existing DocType schema
- Adding custom fields, child tables, or link fields
- Writing DocType hooks (validate, on_submit, before_save)
- Setting up permissions and naming rules

## DocType JSON Schema

See [DocType JSON reference](./references/doctype-json-schema.md) for the complete field specification.

## Python Hooks

See [Hooks patterns reference](./references/hooks-patterns.md) for validate, on_submit, before_save, and other hook patterns.

## Quick Reference

### Creating a New DocType

1. Create folder: `jarz_pos/jarz_pos/doctype/{doctype_folder}/`
2. Create files: `{name}.json`, `{name}.py`, `__init__.py`
3. JSON: Define fields, permissions, naming
4. Python: Implement hooks if needed
5. Register in `modules.txt` if new module

### Naming Conventions
- Folder name: `snake_case` (e.g., `delivery_trip`)
- DocType name in JSON: `Title Case` (e.g., `Delivery Trip`)
- Python class: `PascalCase` (e.g., `DeliveryTrip`)

### Field Types
`Data`, `Link`, `Select`, `Int`, `Float`, `Currency`, `Check`, `Date`, `Datetime`, `Table`, `Text`, `Small Text`, `Long Text`, `Code`, `HTML`, `Image`, `Attach`

### Common Field Options
- `Link` → options = target DocType name
- `Select` → options = `\nOption1\nOption2\nOption3`
- `Table` → options = child DocType name
