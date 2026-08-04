---
description: "Use when: editing DocType JSON schema files, modifying field definitions, adding custom fields to DocTypes"
applyTo: "**/doctype/**/*.json"
---

# DocType Schema Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- DocType schema changes must follow: local edit -> commit -> push to GitHub -> migrate on staging -> migrate on production.
- Never create or fix schema drift directly on a server outside version control.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## Field Naming
- Use `snake_case` for `fieldname`
- Use `Title Case` for `label`
- Prefix custom fields with module context when overriding standard DocTypes

## Field Types
- `Link` → `options` = target DocType name (e.g., `"Sales Invoice"`)
- `Select` → `options` = newline-separated values (e.g., `"\nActive\nInactive"`)
- `Table` → `options` = child DocType name
- `Currency` → always pair with a `currency` field for multi-currency support

## Required Properties
- `fieldname`, `fieldtype`, `label` are always required
- Set `reqd: 1` for mandatory fields
- Set `in_list_view: 1` for fields visible in list view
- Set `in_standard_filter: 1` for filterable fields

## Child Tables
- Child DocType JSON must have `"istable": 1`
- Parent field: `fieldtype: "Table"`, `options: "Child DocType Name"`
