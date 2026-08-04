---
description: "Use when: editing Riverpod providers, StateNotifiers, AsyncNotifiers, or controllers"
applyTo: "**/*_{provider,notifier,controller}.dart"
---

# Riverpod Provider Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- The only valid source-change path is: local edit -> commit -> push to GitHub -> deploy the exact commit to staging -> deploy the exact commit to production.
- Do not leave deployable provider/state changes only in local files.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## Provider Types
- `Provider` — synchronous computed values
- `FutureProvider` — one-shot async data
- `StreamProvider` — reactive streams
- `StateNotifierProvider` — mutable state with complex logic
- `AsyncNotifierProvider` — async state with lifecycle

## Rules
- Use `ref.watch` in `build()` methods (reactive)
- Use `ref.read` in callbacks and event handlers (one-shot)
- Never call `ref.watch` inside conditionals or loops
- Prefer `autoDispose` unless state must persist across navigation
- Keep providers focused: one provider = one concern
- Name pattern: `{feature}{Purpose}Provider` (e.g., `cartItemsProvider`, `orderSubmitNotifierProvider`)
- Use `.family` modifier for parameterised providers

## Error Handling
```dart
ref.listen(myProvider, (prev, next) {
  next.whenOrNull(
    error: (err, stack) => showErrorSnackBar(context, err),
  );
});
```

## State Notifier Pattern
```dart
class CartNotifier extends StateNotifier<AsyncValue<Cart>> {
  CartNotifier(this._repo) : super(const AsyncValue.loading());
  final CartRepository _repo;

  Future<void> addItem(Item item) async {
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() => _repo.addItem(item));
  }
}
```
