#!/usr/bin/env bash
set -euo pipefail
test -f out/lib/main.dart
test -f out/lib/users_view/users_view.dart
test -f out/lib/core/user_management/user_management.dart
test -f out/lib/theme.dart
grep -q "ThemeMode.system" out/lib/main.dart
grep -q "ColorScheme.fromSeed" out/lib/theme.dart
grep -q "'GET'" out/lib/core/user_management/user_management.dart
grep -q "'POST'" out/lib/core/user_management/user_management.dart
grep -q "'PATCH'" out/lib/core/user_management/user_management.dart
grep -q "'/users'" out/lib/core/user_management/user_management.dart
grep -q "CreateUserRequest" out/lib/users_view/users_view.dart
grep -q "listUsers" out/lib/users_view/users_view.dart
grep -q "class Page<T>" out/lib/page/page.dart
grep -q "List<T> items" out/lib/page/page.dart
grep -q "Future<Page<UserRead>> listUsers" out/lib/core/user_management/user_management.dart
grep -q "decodeType0" out/lib/core/user_management/user_management.dart
test ! -e out/lib/generated/user_page.dart
grep -q "showDialog" out/lib/users_view/users_view.dart
grep -q "UpdateUserRequest" out/lib/users_view/users_view.dart
grep -q "updateUser" out/lib/users_view/users_view.dart
grep -q "home: const UsersViewPage()" out/lib/main.dart
grep -q "title: 'Admin Console'" out/lib/main.dart
grep -q "import 'users_view/users_view.dart'" out/lib/main.dart
cd out
flutter pub get
dart format .
dart format --output=none --set-exit-if-changed .
# Infos (for example SDK deprecations in newer Flutter releases) are not generator defects; warnings and errors still fail.
flutter analyze --no-pub --no-fatal-infos
flutter test
