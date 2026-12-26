import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

const apiBase = String.fromEnvironment(
  'NIVARAN_API',
  defaultValue: 'https://dq8boqvd8dkmu.cloudfront.net',
);

class Api {
  Api(this.token);
  final String token;

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token.isNotEmpty) 'Authorization': 'Bearer $token',
      };

  Future<Map<String, dynamic>> get(String path) async {
    final res = await http.get(Uri.parse('$apiBase$path'), headers: _headers);
    return _decode(res);
  }

  Future<Map<String, dynamic>> post(String path, [Map<String, dynamic>? body]) async {
    final res = await http.post(
      Uri.parse('$apiBase$path'),
      headers: _headers,
      body: jsonEncode(body ?? <String, dynamic>{}),
    );
    return _decode(res);
  }

  Future<void> uploadResolutionPhoto(String grievanceId, Uint8List bytes, String filename) async {
    final request = http.MultipartRequest(
      'POST', Uri.parse('$apiBase/api/officer/grievances/$grievanceId/resolution-proof'),
    );
    request.headers['Authorization'] = 'Bearer $token';
    request.files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
    _decode(await http.Response.fromStream(await request.send()));
  }

  Map<String, dynamic> _decode(http.Response res) {
    final raw = res.body.trim();
    if (raw.startsWith('<')) {
      throw ApiException(
        res.statusCode,
        res.statusCode == 200
            ? 'Sign-in failed. Check the username and password.'
            : 'The server returned a web page instead of data. Try again.',
      );
    }
    final payload = raw.isEmpty ? <String, dynamic>{} : jsonDecode(raw);
    if (res.statusCode >= 400) {
      throw ApiException(
        res.statusCode,
        payload is Map ? payload['detail']?.toString() ?? res.body : res.body,
      );
    }
    return payload as Map<String, dynamic>;
  }
}

class ApiException implements Exception {
  ApiException(this.status, this.detail);
  final int status;
  final String detail;
  @override
  String toString() => detail;
}

String pretty(dynamic value) {
  if (value == null) return '—';
  final text = value.toString().trim();
  return text.isEmpty ? '—' : text;
}

String shortTime(dynamic value) {
  final raw = pretty(value);
  if (raw == '—') return raw;
  final parsed = DateTime.tryParse(raw);
  if (parsed == null) return raw;
  // The API sends UTC; officers read deadlines in their own time.
  final t = parsed.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${t.year}-${two(t.month)}-${two(t.day)} ${two(t.hour)}:${two(t.minute)}';
}
