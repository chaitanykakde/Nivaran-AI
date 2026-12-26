import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const apiBase = String.fromEnvironment(
  'NIVARAN_API',
  defaultValue: 'https://dq8boqvd8dkmu.cloudfront.net',
);

void main() => runApp(const SuperAdminApp());

class SuperAdminApp extends StatelessWidget {
  const SuperAdminApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Nivaran Super Admin',
      theme: ThemeData(colorSchemeSeed: const Color(0xFF0B3A6E), useMaterial3: true),
      home: const LoginPage(),
    );
  }
}

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final pass = TextEditingController(text: const String.fromEnvironment('NIVARAN_DEMO_OFFICER_PASSWORD'));
  String? error;

  Future<void> _login() async {
    try {
      final login = await http.post(
        Uri.parse('$apiBase/api/officer/login'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'username': 'superadmin', 'password': pass.text}),
      );
      final body = jsonDecode(login.body) as Map<String, dynamic>;
      if (login.statusCode != 200) {
        throw Exception(body['detail'] ?? 'login failed');
      }
      if (!(body['role'] as String? ?? '').startsWith('SUPER_ADMIN')) {
        throw Exception('not a super admin account');
      }
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(
        builder: (_) => AnalyticsPage(token: body['token'] as String),
      ));
    } catch (exc) {
      setState(() => error = exc.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Super Admin (read-only)')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(children: [
          const Text('Writes are rejected by the API with HTTP 405. This console has no mutate buttons.'),
          TextField(controller: pass, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
          if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
          const SizedBox(height: 12),
          FilledButton(onPressed: _login, child: const Text('Sign in as superadmin')),
        ]),
      ),
    );
  }
}

class AnalyticsPage extends StatefulWidget {
  const AnalyticsPage({super.key, required this.token});
  final String token;
  @override
  State<AnalyticsPage> createState() => _AnalyticsPageState();
}

class _AnalyticsPageState extends State<AnalyticsPage> {
  Map<String, dynamic>? data;
  String? error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final res = await http.get(
        Uri.parse('$apiBase/api/officer/analytics'),
        headers: {'Authorization': 'Bearer ${widget.token}'},
      );
      final body = jsonDecode(res.body) as Map<String, dynamic>;
      if (res.statusCode != 200) {
        throw Exception(body['detail'] ?? res.body);
      }
      setState(() {
        data = body;
        error = null;
      });
    } catch (exc) {
      setState(() => error = exc.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = data;
    return Scaffold(
      appBar: AppBar(
        title: const Text('District analytics'),
        actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      ),
      body: error != null
          ? Center(child: Text(error!))
          : d == null
              ? const Center(child: CircularProgressIndicator())
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Text('Read-only: ${d['read_only']}'),
                    Text('GRV volume: ${d['volume']?['grievances'] ?? '—'} · INC volume: ${d['volume']?['incidents'] ?? '—'}'),
                    Text('SLA breaches: ${d['volume']?['sla_breaches'] ?? '—'} · DEGRADED_VECTOR: ${d['volume']?['degraded_vector'] ?? '—'}'),
                    Text('POST_CLOSURE_SPIKE links: ${d['post_closure_spikes'] ?? 0}'),
                    const SizedBox(height: 12),
                    Text('Department × Taluka', style: Theme.of(context).textTheme.titleMedium),
                    for (final r in (d['dept_taluka'] as List? ?? []))
                      Text('${r['department_id']} · ${r['taluka_id']} · n=${r['n']} · SLA ${r['sla_breaches']}'),
                    const SizedBox(height: 12),
                    Text('Departments', style: Theme.of(context).textTheme.titleMedium),
                    for (final r in (d['by_department'] as List? ?? []))
                      Text('${r['department_id']} · tickets ${r['n']} · SLA ${r['sla_breaches']} · disputes ${r['disputes']}'),
                    const SizedBox(height: 12),
                    Text('Talukas', style: Theme.of(context).textTheme.titleMedium),
                    for (final r in (d['by_taluka'] as List? ?? []))
                      Text('${r['taluka_id']} · ${r['n']}'),
                    const SizedBox(height: 12),
                    Text('Escalation breakdown', style: Theme.of(context).textTheme.titleMedium),
                    for (final r in (d['escalations'] as List? ?? []))
                      Text('${r['reason_code']} · ${r['n']}'),
                    const SizedBox(height: 12),
                    Text('Queue health', style: Theme.of(context).textTheme.titleMedium),
                    for (final r in (d['queue_health'] as List? ?? []))
                      Text('${r['status']} · ${r['n']}'),
                  ],
                ),
    );
  }
}
