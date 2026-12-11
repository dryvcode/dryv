import 'dart:convert';

import 'package:http/http.dart' as http;

/// Shared HTTP transport used by generated feature clients.
class DryvTransport {
  DryvTransport(this.baseUrl, {http.Client? client}) : _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  Future<Object?> send(
    String method,
    String path, {
    Object? body,
    Map<String, String> query = const {},
  }) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query.isEmpty ? null : query);
    final request = http.Request(method, uri);
    if (body != null) {
      request.headers['content-type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    final streamed = await _client.send(request);
    final response = await http.Response.fromStream(streamed);
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError('Dryv request failed: ${response.statusCode}');
    }
    if (response.body.isEmpty) return null;
    return jsonDecode(response.body);
  }
}
