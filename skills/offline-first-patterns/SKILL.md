---
name: offline-first-patterns
description: "Use when: implementing offline-first features, Hive local storage, sync queue, conflict resolution, connectivity monitoring, background sync, offline data persistence in Flutter."
---

# Offline-First Patterns

## When to Use
- Adding offline capability to a feature
- Managing Hive boxes for local storage
- Implementing sync queue for failed operations
- Handling connectivity changes
- Resolving conflicts between local and server data

## Architecture

```
┌─────────────────────────────────┐
│         Feature Layer           │
│  (screens, providers, widgets)  │
├─────────────────────────────────┤
│       Repository Layer          │
│  (online? → API : Hive cache)  │
├─────────────────────────────────┤
│     Offline Core Layer          │
│  ┌──────────┐ ┌──────────────┐ │
│  │Hive Boxes│ │  Sync Queue  │ │
│  └──────────┘ └──────────────┘ │
│  ┌──────────────────────────┐  │
│  │ Connectivity Monitoring  │  │
│  └──────────────────────────┘  │
└─────────────────────────────────┘
```

See [Hive caching](./references/hive-caching.md) for storage patterns.
See [Sync queue](./references/sync-queue.md) for retry and conflict resolution.

## Key Principles

1. **Read from cache first**, then refresh from server in background
2. **Write to server first** if online; queue if offline
3. **Queue is persistent** — survives app restart (stored in Hive)
4. **Conflict resolution**: server wins (last-write-wins) unless user explicitly chooses
5. **UI always works** — show cached data, indicate sync status
