---
description: "Use when: editing Jarz POS API endpoint files, creating whitelisted methods, modifying POS backend API logic"
applyTo: "**/jarz_pos/api/*.py"
---

# Jarz POS API Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- The only valid source-change path is: local edit -> commit -> push to GitHub -> pull/deploy on staging -> pull/deploy on production.
- Do not leave task-relevant API changes only in local files or on servers.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## Endpoint Pattern
- All endpoints use `@frappe.whitelist()`
- URL: `/api/method/jarz_pos.api.{module}.{function}`
- Always check permissions: `frappe.has_permission("DocType", throw=True)`

## Response Format
```python
return {"success": True, "data": result}
# or for errors:
frappe.throw(_("Error message"))
```

## Error Handling
- Wrap main logic in try/except
- Log errors: `frappe.log_error(f"endpoint_name: {str(e)}")`
- Return user-friendly messages via `frappe.throw()`

## Security
- NEVER use raw SQL with string concatenation — use parameterized queries
- Always validate input parameters before processing
- Check document permissions before returning data

## ISOLATION
- NEVER import from `jarz_woocommerce_integration`
- Only use standard Frappe/ERPNext APIs
