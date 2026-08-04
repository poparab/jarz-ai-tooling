---
description: "Generate tests for existing code"
agent: "jarz"
---

# Generate Tests

## Target File or Feature
{{ FILE_PATH_OR_FEATURE }}

## Test Type
<!--
Flutter:
  unit         - Pure Dart logic, no network (test/features/ or test/core/)
  widget       - Widget rendering with ProviderScope overrides
  golden       - Visual snapshot (test/goldens/), requires --update-goldens on first run
  contract     - Load fixture JSON → Model.fromJson() → assert key fields (test/contracts/)
  stress       - Offline queue / network flap stress scenarios (test/stress/)
  integration  - E2E on real device (integration_test/), 45s max per file

Backend (Python):
  unit         - unittest.TestCase with mocked frappe (test/)
  gl           - FrappeTestCase querying real GL Entry table (test_gl_verification_case*.py)
-->
{{ TEST_TYPE }}

## Focus Areas
<!-- Happy path, edge cases, error handling, specific scenarios, GL balance checks -->
- {{ FOCUS_1 }}
- {{ FOCUS_2 }}

## Notes
<!-- Known constraints, mock requirements, test data setup, fixture JSON format -->
