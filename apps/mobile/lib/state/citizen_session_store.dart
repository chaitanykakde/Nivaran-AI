import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

class CitizenSession {
  const CitizenSession({
    required this.token,
    required this.email,
    this.expiresAt,
  });

  final String token;
  final String email;
  final DateTime? expiresAt;

  Map<String, dynamic> toJson() => {
        'token': token,
        'email': email,
        if (expiresAt != null) 'expires_at': expiresAt!.toUtc().toIso8601String(),
      };

  static CitizenSession? fromJson(Object? raw) {
    if (raw is! Map) return null;
    final token = raw['token']?.toString() ?? '';
    final email = raw['email']?.toString() ?? '';
    if (token.isEmpty || email.isEmpty) return null;
    return CitizenSession(
      token: token,
      email: email,
      expiresAt: DateTime.tryParse(raw['expires_at']?.toString() ?? ''),
    );
  }
}

abstract class CitizenSessionStore {
  Future<CitizenSession?> load();
  Future<void> save(CitizenSession session);
  Future<void> clear();
}

class MemoryCitizenSessionStore implements CitizenSessionStore {
  CitizenSession? _session;

  @override
  Future<CitizenSession?> load() async => _session;

  @override
  Future<void> save(CitizenSession session) async => _session = session;

  @override
  Future<void> clear() async => _session = null;
}

class PrefsCitizenSessionStore implements CitizenSessionStore {
  static const _key = 'nivaran.citizen.session';

  @override
  Future<CitizenSession?> load() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key);
    if (raw == null || raw.isEmpty) return null;
    try {
      return CitizenSession.fromJson(jsonDecode(raw));
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> save(CitizenSession session) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, jsonEncode(session.toJson()));
  }

  @override
  Future<void> clear() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_key);
  }
}
