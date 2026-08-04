---
name: flutter-clean-architecture
description: "Use when: creating Flutter feature modules, Riverpod providers, GoRouter routes, Freezed models, repository classes, clean architecture scaffolding, state management patterns."
---

# Flutter Clean Architecture

## When to Use
- Scaffolding a new feature module
- Creating Riverpod providers/notifiers
- Setting up GoRouter routes
- Creating Freezed data models
- Implementing the repository pattern

## Feature Module Structure

```
lib/src/features/{feature_name}/
├── data/
│   ├── repositories/
│   │   └── {feature}_repository.dart
│   └── models/
│       └── {model}.dart
├── presentation/
│   ├── screens/
│   │   └── {feature}_screen.dart
│   ├── widgets/
│   └── providers/
│       └── {feature}_provider.dart
```

## Patterns

See [Riverpod patterns](./references/riverpod-patterns.md) for state management.
See [GoRouter patterns](./references/gorouter-patterns.md) for routing.

## Quick Reference

### New Feature Checklist
1. Create folder structure under `lib/src/features/{name}/`
2. Define Freezed models in `data/models/`
3. Create repository in `data/repositories/`
4. Create Riverpod provider in `presentation/providers/`
5. Build screen in `presentation/screens/`
6. Register route in `lib/src/core/router.dart`
7. Run `flutter pub run build_runner build --delete-conflicting-outputs`

### Code Generation (ALWAYS after model/provider changes)
```bash
cd jarz_pos && flutter pub run build_runner build --delete-conflicting-outputs
```
