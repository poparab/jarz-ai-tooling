# Sync Queue Patterns

## Queue Item Structure

```dart
@freezed
class SyncQueueItem with _$SyncQueueItem {
  const factory SyncQueueItem({
    required String id,
    required String type,         // 'create_invoice', 'update_customer', etc.
    required Map<String, dynamic> payload,
    required DateTime createdAt,
    @Default(0) int retryCount,
    @Default(5) int maxRetries,
    String? lastError,
  }) = _SyncQueueItem;
}
```

## Queue Manager

```dart
class SyncQueueManager {
  late Box<Map> _queueBox;

  Future<void> init() async {
    _queueBox = await Hive.openBox<Map>('sync_queue_box');
  }

  /// Add operation to queue
  Future<void> enqueue(SyncQueueItem item) async {
    await _queueBox.put(item.id, item.toJson());
  }

  /// Process all pending items (FIFO)
  Future<void> processQueue() async {
    final items = _queueBox.values
        .map((v) => SyncQueueItem.fromJson(Map<String, dynamic>.from(v)))
        .toList()
      ..sort((a, b) => a.createdAt.compareTo(b.createdAt));

    for (final item in items) {
      if (item.retryCount >= item.maxRetries) {
        // Dead letter — log and skip
        continue;
      }
      try {
        await _executeItem(item);
        await _queueBox.delete(item.id); // Success — remove
      } catch (e) {
        // Update retry count with exponential backoff
        final updated = item.copyWith(
          retryCount: item.retryCount + 1,
          lastError: e.toString(),
        );
        await _queueBox.put(item.id, updated.toJson());
      }
    }
  }

  Future<void> _executeItem(SyncQueueItem item) async {
    switch (item.type) {
      case 'create_invoice':
        await _invoiceApi.create(item.payload);
      case 'update_customer':
        await _customerApi.update(item.payload);
      // Add more types as needed
    }
  }
}
```

## Connectivity-Triggered Sync

```dart
class ConnectivitySyncService {
  final ConnectivityMonitor _connectivity;
  final SyncQueueManager _queue;

  void init() {
    _connectivity.onStatusChange.listen((isOnline) {
      if (isOnline) {
        _queue.processQueue();
      }
    });
  }
}
```

## Conflict Resolution

```dart
enum ConflictStrategy {
  serverWins,    // Default — server data overwrites local
  localWins,     // Local changes overwrite server
  askUser,       // Present both versions to user
}

Future<T> resolveConflict<T>({
  required T serverVersion,
  required T localVersion,
  required DateTime serverModified,
  required DateTime localModified,
  ConflictStrategy strategy = ConflictStrategy.serverWins,
}) async {
  switch (strategy) {
    case ConflictStrategy.serverWins:
      return serverVersion;
    case ConflictStrategy.localWins:
      return localVersion;
    case ConflictStrategy.askUser:
      // Show dialog, return user's choice
      return serverVersion; // fallback
  }
}
```
