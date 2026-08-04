---
description: "Create a new Frappe DocType with fields, permissions, and hooks"
agent: "jarz"
---

# New DocType: {{ DOCTYPE_NAME }}

## App
<!-- jarz_pos OR jarz_woocommerce_integration -->
{{ APP_NAME }}

## Module
{{ MODULE_NAME }}

## Fields
| Fieldname | Label | Type | Required | Options |
|-----------|-------|------|----------|---------|
| {{ fieldname }} | {{ label }} | {{ type }} | {{ 0/1 }} | {{ options }} |

## Is Child Table?
{{ yes/no }}

## Naming Rule
<!-- autoname, naming_series, prompt, field:fieldname, format:PREFIX-.##### -->
{{ NAMING_RULE }}

## Permissions
| Role | Read | Write | Create | Delete |
|------|------|-------|--------|--------|
| {{ role }} | 1 | {{ 0/1 }} | {{ 0/1 }} | {{ 0/1 }} |

## Notes
<!-- Lifecycle hooks, custom validations, links to parent doctypes -->
