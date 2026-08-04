---
description: "Use when: editing or creating Flutter test files"
applyTo: "**/*_test.dart"
---

# Flutter Test Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- Test coverage for deployable changes must follow the same GitHub-tracked commit that reaches staging and production.
- Do not validate one local code state and deploy another.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## Critical: 50-Second Crash Limit
Tests that exceed ~50 seconds cause app crashes. Split long-running test suites.

## Structure (AAA Pattern)
```dart
test('should do X when Y', () {
  // Arrange
  final sut = MyClass();

  // Act
  final result = sut.doSomething();

  // Assert
  expect(result, expectedValue);
});
```

## Rules
- Group related tests with `group()`
- Use descriptive names: `'should {expected} when {condition}'`
- Mock external dependencies (API, storage) — never hit real servers
- Use `ProviderContainer` overrides for Riverpod tests
- Avoid generic catch blocks in tests — let errors propagate
- One assertion concept per test (multiple `expect` OK if same concept)
- Use `setUp()` / `tearDown()` for shared fixtures
- For widget tests, always `await tester.pumpAndSettle()`

## Running Tests
```bash
flutter test                           # all tests
flutter test test/unit/                # unit only
flutter test --name "pattern"          # by name
flutter test --timeout 30s             # with timeout
```

## Mocking
```dart
@GenerateMocks([MyRepository])
void main() {
  late MockMyRepository mockRepo;
  setUp(() => mockRepo = MockMyRepository());
}
```
