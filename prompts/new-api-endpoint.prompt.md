---
description: "Create a new Frappe whitelisted API endpoint"
agent: "jarz"
---

# New API Endpoint

## App
<!-- jarz_pos OR jarz_woocommerce_integration (never both) -->
{{ APP_NAME }}

## Endpoint Path
`/api/method/{{ APP_NAME }}.api.{{ MODULE }}.{{ FUNCTION_NAME }}`

## HTTP Method
{{ GET | POST }}

## Parameters
| Name | Type | Required | Description |
|------|------|----------|-------------|
| {{ param }} | {{ type }} | {{ yes/no }} | {{ desc }} |

## Response Shape
```json
{
  "message": {}
}
```

## Notes
<!-- Business logic, validation rules, permissions -->
