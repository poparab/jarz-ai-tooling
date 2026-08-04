# GoRouter Routing Patterns

## Route Registration

Routes are defined in `lib/src/core/router.dart`:

```dart
final router = GoRouter(
  initialLocation: '/login',
  routes: [
    GoRoute(
      path: '/login',
      builder: (context, state) => const LoginScreen(),
    ),
    ShellRoute(
      builder: (context, state, child) => AppShell(child: child),
      routes: [
        GoRoute(
          path: '/pos',
          builder: (context, state) => const PosScreen(),
        ),
        GoRoute(
          path: '/feature',
          builder: (context, state) => const FeatureScreen(),
          routes: [
            GoRoute(
              path: 'detail/:id',
              builder: (context, state) {
                final id = state.pathParameters['id']!;
                return FeatureDetailScreen(id: id);
              },
            ),
          ],
        ),
      ],
    ),
  ],
);
```

## Navigation

```dart
// Push to route
context.go('/feature');

// Push with parameters
context.go('/feature/detail/$id');

// Push and return value
final result = await context.push<String>('/feature/select');

// Go back
context.pop();

// Replace current route
context.pushReplacement('/pos');
```

## Route with Query Parameters

```dart
GoRoute(
  path: '/search',
  builder: (context, state) {
    final query = state.uri.queryParameters['q'] ?? '';
    return SearchScreen(query: query);
  },
),

// Navigate with query params
context.go('/search?q=term');
```

## Route Guards (Redirect)

```dart
final router = GoRouter(
  redirect: (context, state) {
    final isLoggedIn = ref.read(authProvider).isLoggedIn;
    if (!isLoggedIn && !state.matchedLocation.startsWith('/login')) {
      return '/login';
    }
    return null; // no redirect
  },
  // ...routes
);
```
