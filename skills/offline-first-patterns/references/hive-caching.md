# Hive Caching Patterns

## Box Naming Convention

```dart
class HiveBoxNames {
  static const String invoices = 'invoices_box';
  static const String customers = 'customers_box';
  static const String settings = 'settings_box';
  static const String syncQueue = 'sync_queue_box';
}
```

## Type Adapter Registration

```dart
// In main.dart or app initialization
await Hive.initFlutter();
Hive.registerAdapter(InvoiceModelAdapter());
Hive.registerAdapter(CustomerModelAdapter());
```

## Basic CRUD Operations

```dart
class InvoiceCache {
  late Box<InvoiceModel> _box;

  Future<void> init() async {
    _box = await Hive.openBox<InvoiceModel>(HiveBoxNames.invoices);
  }

  // Store
  Future<void> cacheInvoice(InvoiceModel invoice) async {
    await _box.put(invoice.name, invoice);
  }

  // Retrieve
  InvoiceModel? getInvoice(String name) {
    return _box.get(name);
  }

  // List all
  List<InvoiceModel> getAllInvoices() {
    return _box.values.toList();
  }

  // Delete
  Future<void> removeInvoice(String name) async {
    await _box.delete(name);
  }

  // Clear all
  Future<void> clearAll() async {
    await _box.clear();
  }
}
```

## Cache-First Repository Pattern

```dart
class InvoiceRepository {
  final Dio _dio;
  final InvoiceCache _cache;

  Future<List<InvoiceModel>> getInvoices() async {
    try {
      // Try server first
      final response = await _dio.get('/api/method/jarz_pos.api.invoices.get_invoices');
      final invoices = (response.data['message'] as List)
          .map((e) => InvoiceModel.fromJson(e))
          .toList();
      
      // Update cache
      for (final inv in invoices) {
        await _cache.cacheInvoice(inv);
      }
      return invoices;
    } catch (e) {
      // Fallback to cache
      final cached = _cache.getAllInvoices();
      if (cached.isNotEmpty) return cached;
      rethrow;
    }
  }
}
```

## Hive with Freezed

Generate Hive type adapters for Freezed models:
```dart
@freezed
@HiveType(typeId: 1)
class InvoiceModel with _$InvoiceModel {
  @HiveField(0) final String name;
  @HiveField(1) final double total;
  // ...
}
```

Or manually create adapters for simpler serialization.
