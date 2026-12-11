import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart';
import 'package:dryv_flutter_app/main.dart';
import 'package:dryv_flutter_app/transport.dart';
import 'package:dryv_flutter_app/users_view/users_view.dart';
import 'package:dryv_flutter_app/core/user_management/user_management.dart';
import 'package:dryv_flutter_app/user_query/user_query.dart';
import 'package:dryv_flutter_app/page/page.dart' as dryv_models;
import 'package:dryv_flutter_app/update_user_request/update_user_request.dart';
import 'package:dryv_flutter_app/user_status/user_status.dart';
import 'package:dryv_flutter_app/user_read/user_read.dart';
import 'package:http/testing.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';

void main() {
  testWidgets('generated application opens its user destination', (tester) async {
    await tester.pumpWidget(const DryvApplication());
    await tester.pump();
    expect(find.text('Users'), findsWidgets);
  });

  test('generated client sends only edit fields', () async {
    final requests = <http.Request>[];
    final transport = DryvTransport('http://localhost', client: MockClient((request) async {
      requests.add(request);
      if (request.method == 'GET') {
        return http.Response(jsonEncode({'items': [{'id': 'u1', 'externalCustomerId': 'e1', 'displayName': 'Before', 'status': 'active', 'createdAt': '2026-01-01T00:00:00Z'}], 'total': 1}), 200);
      }
      return http.Response(jsonEncode({'id': 'u1', 'externalCustomerId': 'e1', 'displayName': 'After', 'status': 'suspended', 'createdAt': '2026-01-01T00:00:00Z'}), 200);
    }));
    final api = CoreUserManagementApi(transport);
    final dryv_models.Page<UserRead> page = await api.listUsers(input: const UserQuery());
    expect(page.items.single.displayName, 'Before');
    final updated = await api.updateUser(id: 'u1', update: UpdateUserRequest(displayName: 'After', status: UserStatus.suspended));
    expect(updated.displayName, 'After');
    expect(requests.last.method, 'PATCH');
    expect(requests.last.url.path, '/users/u1');
    expect(jsonDecode(requests.last.body), {'displayName': 'After', 'status': 'suspended'});
  });

  testWidgets('edit interaction refreshes users after a successful PATCH', (tester) async {
    var listCalls = 0;
    final transport = DryvTransport('http://localhost', client: MockClient((request) async {
      if (request.method == 'GET') {
        listCalls++;
        final name = listCalls == 1 ? 'Before' : 'After';
      return http.Response(jsonEncode({'items': [{'id': 'u1', 'externalCustomerId': 'e1', 'displayName': name, 'status': 'active', 'createdAt': '2026-01-01T00:00:00Z'}], 'total': 1}), 200);
      }
      return http.Response(jsonEncode({'id': 'u1', 'externalCustomerId': 'e1', 'displayName': 'After', 'status': 'active', 'createdAt': '2026-01-01T00:00:00Z'}), 200);
    }));
    await tester.pumpWidget(MaterialApp(home: UsersViewPage(api: CoreUserManagementApi(transport))));
    await tester.pumpAndSettle();
    expect(find.text('Before'), findsOneWidget);
    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).first, 'After');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(find.text('After'), findsOneWidget);
    expect(listCalls, 2);
  });
}
