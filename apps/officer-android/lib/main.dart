import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const apiBase = String.fromEnvironment('NIVARAN_API', defaultValue: 'http://localhost:8000');

void main() => runApp(const OfficerApp());

class OfficerApp extends StatelessWidget {
  const OfficerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Nivaran Officer',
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
  final user = TextEditingController(text: 'officer.d001');
  final pass = TextEditingController();
  String? error;

  Future<void> _login() async {
    final res = await http.post(
      Uri.parse('$apiBase/api/officer/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'username': user.text, 'password': pass.text}),
    );
    if (res.statusCode != 200) {
      setState(() => error = 'Login failed');
      return;
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    if (!mounted) return;
    Navigator.of(context).pushReplacement(MaterialPageRoute(
      builder: (_) => QueuePage(token: data['token'] as String, title: data['username'] as String),
    ));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Officer sign in')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(children: [
          TextField(controller: user, decoration: const InputDecoration(labelText: 'Username')),
          TextField(controller: pass, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
          if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
          const SizedBox(height: 12),
          FilledButton(onPressed: _login, child: const Text('Sign in')),
        ]),
      ),
    );
  }
}

class QueuePage extends StatefulWidget {
  const QueuePage({super.key, required this.token, required this.title});
  final String token;
  final String title;
  @override
  State<QueuePage> createState() => _QueuePageState();
}

class _QueuePageState extends State<QueuePage> {
  int tab = 0;
  Map<String, dynamic>? incidents;
  Map<String, dynamic>? direct;

  Future<Map<String, dynamic>> _get(String path) async {
    final res = await http.get(
      Uri.parse('$apiBase$path'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    final inc = await _get('/api/officer/incidents');
    final dir = await _get('/api/officer/direct-grievances');
    setState(() {
      incidents = inc;
      direct = dir;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: tab == 0 ? _incidentList() : _directList(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (i) => setState(() => tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.hub), label: '#INC queue'),
          NavigationDestination(icon: Icon(Icons.privacy_tip), label: 'Sensitive / Direct'),
        ],
      ),
    );
  }

  Widget _incidentList() {
    final rows = (incidents?['incidents'] as List?) ?? [];
    return ListView(
      children: [
        for (final raw in rows)
          ExpansionTile(
            title: Text('#${raw['incident_code']}'),
            subtitle: Text('${raw['category_id']} · ${raw['taluka_id']} · ${raw['member_count']} #GRV'),
            children: [
              for (final g in (raw['grievances'] as List? ?? []))
                ListTile(title: Text('#${g['grievance_id']}'), subtitle: Text('${g['status']} · ${g['routing_lane'] ?? ''}')),
            ],
          ),
      ],
    );
  }

  Widget _directList() {
    final rows = (direct?['grievances'] as List?) ?? [];
    return ListView(
      children: [
        for (final g in rows)
          ListTile(
            title: Text('#${g['grievance_id']}'),
            subtitle: Text('${g['status']} · ${g['category_id']} · ${g['anon_relay_token'] ?? '—'}'),
          ),
      ],
    );
  }
}
