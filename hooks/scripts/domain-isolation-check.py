#!/usr/bin/env python3
"""Hook: Enforce domain isolation — deny edits that cross app boundaries."""
import json
import sys

# Domain boundaries: files matching these paths belong to their respective domain.
#
#   jarz_pos <-/-> jarz_woocommerce_integration : PEERS, isolated both ways.
#   jarz_courier ---> jarz_pos                  : LAYERED, one way only.
#
# jarz_courier declares required_apps = ["jarz_pos"] and is a client of the
# fulfilment domain, so importing DOWN is correct. Importing UP would make the
# dependency a cycle and stop jarz_pos being deployable on its own.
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

# Cross-import patterns that should never appear. The absence of a
# jarz_courier -> jarz_pos rule is intentional, not an oversight.
FORBIDDEN_CROSS_IMPORTS = [
    # WooCommerce code must never import from jarz_pos
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "from jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "import jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    # jarz_pos must never import from WooCommerce
    {"file_domain": "jarz_pos", "import_pattern": "from jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
    {"file_domain": "jarz_pos", "import_pattern": "import jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
    # Nothing may import UP into jarz_courier
    {"file_domain": "jarz_pos", "import_pattern": "from jarz_courier", "reason": "jarz_pos must not import from jarz_courier - the dependency is one-way"},
    {"file_domain": "jarz_pos", "import_pattern": "import jarz_courier", "reason": "jarz_pos must not import from jarz_courier - the dependency is one-way"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "from jarz_courier", "reason": "WooCommerce app must not import from jarz_courier"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "import jarz_courier", "reason": "WooCommerce app must not import from jarz_courier"},
    # jarz_courier is layered on jarz_pos only - never on the WooCommerce app
    {"file_domain": "jarz_courier", "import_pattern": "from jarz_woocommerce_integration", "reason": "jarz_courier must not import from jarz_woocommerce_integration"},
    {"file_domain": "jarz_courier", "import_pattern": "import jarz_woocommerce_integration", "reason": "jarz_courier must not import from jarz_woocommerce_integration"},
]

def get_file_domain(filepath):
    for domain, patterns in DOMAINS.items():
        for pattern in patterns:
            if pattern in filepath.replace("\\", "/"):
                return domain
    return None

def main():
    data = json.load(sys.stdin)
    tool_name = data.get("toolName", "")

    # Only check file edit tools
    if tool_name not in ("replace_string_in_file", "create_file", "edit_file", "write_file", "multi_replace_string_in_file"):
        json.dump({"decision": "allow"}, sys.stdout)
        return

    tool_input = data.get("toolInput", {})
    filepath = tool_input.get("filePath", tool_input.get("file_path", ""))
    new_content = tool_input.get("newString", tool_input.get("content", tool_input.get("new_string", "")))

    file_domain = get_file_domain(filepath)
    if not file_domain:
        json.dump({"decision": "allow"}, sys.stdout)
        return

    # Check for forbidden cross-imports in new content
    for rule in FORBIDDEN_CROSS_IMPORTS:
        if rule["file_domain"] == file_domain and rule["import_pattern"] in new_content:
            json.dump({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"DOMAIN ISOLATION VIOLATION: {rule['reason']}. The apps jarz_pos and jarz_woocommerce_integration must remain completely independent."
                }
            }, sys.stdout)
            return

    json.dump({"decision": "allow"}, sys.stdout)

if __name__ == "__main__":
    main()
