---
description: "Use when: editing Flutter data model files, Freezed classes, entity definitions, JSON serialization models"
applyTo: "**/{models,entities}/**/*.dart"
---

# Flutter Model Conventions

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- The only valid source-change path is: local edit -> commit -> push to GitHub -> deploy the exact commit to staging -> deploy the exact commit to production.
- Do not leave deployable Flutter model changes only in local files.
- If any environment diverges, stop and reconcile through GitHub before continuing.

## Freezed Pattern
```dart
@freezed
class MyModel with _$MyModel {
  const factory MyModel({
    required String name,
    @JsonKey(name: 'field_name') String? fieldName,
    @Default(0) int count,
  }) = _MyModel;
  factory MyModel.fromJson(Map<String, dynamic> json) => _$MyModelFromJson(json);
}
```

## Rules
- Use `@JsonKey(name: 'snake_case')` when Dart field name differs from JSON key
- Use `required` for non-nullable fields that must be provided
- Use `@Default(value)` for fields with sensible defaults
- Use nullable `Type?` for optional fields from the API
- Always include `fromJson` factory
- After changes: `flutter pub run build_runner build --delete-conflicting-outputs`
