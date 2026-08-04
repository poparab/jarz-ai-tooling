#!/usr/bin/env python3
"""Claude Code PreToolUse hook: enforce jarz_pos <-> WooCommerce domain isolation.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

Reads Claude's hook payload on stdin for Edit/Write/MultiEdit tools and denies
writes that introduce a forbidden cross-app import. The two Frappe apps
jarz_pos and jarz_woocommerce_integration must never import from each other.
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
}

FORBIDDEN_CROSS_IMPORTS = [
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "from jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    {"file_domain": "jarz_woocommerce_integration", "import_pattern": "import jarz_pos", "reason": "WooCommerce app must not import from jarz_pos"},
    {"file_domain": "jarz_pos", "import_pattern": "from jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
    {"file_domain": "jarz_pos", "import_pattern": "import jarz_woocommerce_integration", "reason": "jarz_pos must not import from jarz_woocommerce_integration"},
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
                        "jarz_pos and jarz_woocommerce_integration must remain fully independent."
                    ),
                }
            }, sys.stdout)
            sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
