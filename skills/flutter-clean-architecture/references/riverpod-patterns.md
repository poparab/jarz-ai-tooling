# Riverpod State Management Patterns

## Provider Types

### AsyncNotifierProvider (most common)
```dart
import 'package:riverpod_annotation/riverpod_annotation.dart';
part 'feature_provider.g.dart';

@riverpod
class FeatureNotifier extends _$FeatureNotifier {
  @override
  FutureOr<List<FeatureModel>> build() async {
    final repo = ref.watch(featureRepositoryProvider);
    return repo.fetchAll();
  }

  Future<void> addItem(FeatureModel item) async {
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() async {
      final repo = ref.read(featureRepositoryProvider);
      await repo.create(item);
      return repo.fetchAll();
    });
  }
}
```

### Simple Provider (for repositories/services)
```dart
@riverpod
FeatureRepository featureRepository(Ref ref) {
  final dio = ref.watch(dioProvider);
  return FeatureRepository(dio);
}
```

### StateNotifierProvider (for complex state)
```dart
@riverpod
class FeatureFormNotifier extends _$FeatureFormNotifier {
  @override
  FeatureFormState build() {
    return const FeatureFormState();
  }

  void updateField(String value) {
    state = state.copyWith(field: value);
  }
}
```

## ref.watch vs ref.read

| Method | When | Reactivity |
|--------|------|-----------|
| `ref.watch(provider)` | In `build()` methods, widget `build()` | Rebuilds when value changes |
| `ref.read(provider)` | In callbacks, event handlers, one-time reads | No rebuild |
| `ref.listen(provider, callback)` | Side effects on changes | Callback fires on change |

## Error Handling in Providers

```dart
@override
FutureOr<Data> build() async {
  try {
    return await repo.fetch();
  } catch (e) {
    // Generic catch — NEVER use `on DioException catch`
    throw Exception('Failed to load: $e');
  }
}
```

## Watching Multiple Providers

```dart
@override
FutureOr<CombinedState> build() async {
  final items = await ref.watch(itemsProvider.future);
  final settings = await ref.watch(settingsProvider.future);
  return CombinedState(items: items, settings: settings);
}
```
