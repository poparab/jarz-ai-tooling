#!/usr/bin/env python3
"""Claude Code PreToolUse hook: enforce Frappe app domain isolation.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

Reads Claude's hook payload on stdin for Edit/Write/MultiEdit tools and denies
writes that introduce a forbidden cross-app import.

Two different relationships are enforced:

  jarz_pos  <-/->  jarz_woocommerce_integration
      PEERS. Separate bounded contexts, isolated in BOTH directions.

  jarz_courier  --->  jarz_pos
      LAYERED, one way only. jarz_courier is a client of the fulfilment domain
      (Courier Transaction, Delivery Trip, the invoice state machine) and
      declares required_apps = ["jarz_pos"], so importing DOWN is correct and
      deliberately permitted. Importing UP is not: jarz_pos must never depend on
      jarz_courier, or the dependency becomes a cycle and jarz_pos can no longer
      be deployed or reasoned about on its own.

Note the asymmetry — the absence of a jarz_courier -> jarz_pos rule below is
intentional, not an oversight. Before 2026-08-05 jarz_courier paths matched no
domain at all, so get_file_domain() returned None and every import in or out of
it was silently allowed.
"""
import json
import sys

DOMAINS = {
    "jarz_pos": [
        "jarz_pos/jarz_pos/",
        "jarz_pos/api/",
        "apps/jarz_pos/",
    ],
    "jarz_woocommerce_integration": [
        "jarz_woocommerce_integration/",
        "apps/jarz_woocommerce_integration/",
    ],
    "jarz_courier": [
        "jarz_courier/jarz_courier/",
        "apps/jarz_courier/",
    ],
}

FORBIDDEN_CROSS_IMPORTS = [
    # Peers: jarz_pos <-> WooCommerce, blocked both ways.
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "from jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "import jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    {"file_domain": "jarz_pos", "import_pattern": "from jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
    {"file_domain": "jarz_pos", "import_pattern": "import jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
    # Layering: nothing may import UP into jarz_courier. jarz_courier importing
    # jarz_pos is allowed and has no rule here by design.
    {"file_domain": "jarz_pos", "import_pattern": "from jarz_courier", "reason": "jarz_pos must not import from jarz_courier - the dependency is one-way (jarz_courier depends on jarz_pos)"},
    {"file_domain": "jarz_pos", "import_pattern": "import jarz_courier", "reason": "jarz_pos must not import from jarz_courier - the dependency is one-way (jarz_courier depends on jarz_pos)"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "from jarz_courier", "reason": "WooCommerce app must not import from jarz_courier"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "import jarz_courier", "reason": "WooCommerce app must not import from jarz_courier"},
    # jarz_courier is layered on jarz_pos only - never on the WooCommerce app.
    {"file_domain": "jarz_courier", "import_pattern": "from jarz_woocommerce_integration", "reason": "jarz_courier must not import from jarz_woocommerce_integration"},
    {"file_domain": "jarz_courier", "import_pattern": "import jarz_woocommerce_integration", "reason": "jarz_courier must not import from jarz_woocommerce_integration"},
]


def get_file_domain(filepath):
    norm = filepath.replace("\\", "/")
    for domain, patterns in DOMAINS.items():
        for pattern in patterns:
            if pattern in norm:
                return domain
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = data.get("tool_name", data.get("toolName", ""))
    if tool_name not in ("Edit", "Write", "MultiEdit", "create_file", "replace_string_in_file"):
        sys.exit(0)

    tool_input = data.get("tool_input", data.get("toolInput", {}))
    filepath = tool_input.get("file_path", tool_input.get("filePath", ""))
    # Cover Write (content), Edit (new_string), MultiEdit (edits[].new_string)
    new_content = tool_input.get("content", "") or tool_input.get("new_string", "")
    for edit in tool_input.get("edits", []) or []:
        new_content += "\n" + edit.get("new_string", "")

    file_domain = get_file_domain(filepath)
    if not file_domain:
        sys.exit(0)

    for rule in FORBIDDEN_CROSS_IMPORTS:
        if rule["file_domain"] == file_domain and rule["import_pattern"] in new_content:
            json.dump({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        f"DOMAIN ISOLATION VIOLATION: {rule['reason']}. "
                        "jarz_pos and jarz_woocommerce_integration are peers and must remain "
                        "fully independent; jarz_courier depends on jarz_pos one-way only."
                    ),
                }
            }, sys.stdout)
            sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
