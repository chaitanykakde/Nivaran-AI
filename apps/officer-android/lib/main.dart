import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const apiBase = String.fromEnvironment(
  'NIVARAN_API',
  defaultValue: 'http://13.205.167.174:8000',
);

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

  Map<String, dynamic> _decode(http.Response res) {
    final payload = res.body.isEmpty ? <String, dynamic>{} : jsonDecode(res.body);
    if (res.statusCode >= 400) {
      throw ApiException(res.statusCode, payload is Map ? payload['detail']?.toString() ?? res.body : res.body);
    }
    return payload as Map<String, dynamic>;
  }
}

class ApiException implements Exception {
  ApiException(this.status, this.detail);
  final int status;
  final String detail;
  @override
  String toString() => '$status $detail';
}

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final user = TextEditingController(text: 'officer.d002');
  final pass = TextEditingController(text: const String.fromEnvironment('NIVARAN_DEMO_OFFICER_PASSWORD'));
  String? error;
  bool busy = false;

  Future<void> _login() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final data = await Api('').post('/api/officer/login', {
        'username': user.text.trim(),
        'password': pass.text,
      });
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(
        builder: (_) => QueuePage(
          token: data['token'] as String,
          title: '${data['username']} · ${data['department_id'] ?? 'district'}',
          role: data['role'] as String? ?? 'OFFICER',
        ),
      ));
    } catch (exc) {
      setState(() => error = exc.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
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
          FilledButton(onPressed: busy ? null : _login, child: const Text('Sign in')),
        ]),
      ),
    );
  }
}

class QueuePage extends StatefulWidget {
  const QueuePage({super.key, required this.token, required this.title, required this.role});
  final String token;
  final String title;
  final String role;
  @override
  State<QueuePage> createState() => _QueuePageState();
}

class _QueuePageState extends State<QueuePage> {
  int tab = 0;
  Map<String, dynamic>? incidents;
  Map<String, dynamic>? direct;
  String? error;

  Api get api => Api(widget.token);

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    try {
      final inc = await api.get('/api/officer/incidents');
      final dir = await api.get('/api/officer/direct-grievances');
      setState(() {
        incidents = inc;
        direct = dir;
        error = null;
      });
    } catch (exc) {
      setState(() => error = exc.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title),
        actions: [IconButton(onPressed: _refresh, icon: const Icon(Icons.refresh))],
      ),
      body: error != null
          ? Center(child: Text(error!))
          : (tab == 0 ? _incidentList() : _directList()),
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
    if (rows.isEmpty) {
      return const Center(child: Text('No open incidents.'));
    }
    return ListView(
      children: [
        for (final raw in rows)
          ExpansionTile(
            title: Text('#${raw['incident_code']}'),
            subtitle: Text(
              '${raw['category_id']} · ${raw['taluka_id']} · members ${raw['member_count']} · ${raw['status']} · SLA ${raw['sla_deadline'] ?? '—'}',
            ),
            children: [
              for (final g in (raw['grievances'] as List? ?? []))
                ListTile(
                  title: Text('#${g['grievance_id']}'),
                  subtitle: Text('${g['status']} · ${g['routing_lane'] ?? ''} · SLA ${g['sla_due_at'] ?? '—'}'),
                  trailing: (g['locked'] == true) ? const Chip(label: Text('LOCKED')) : null,
                  onTap: () => _openCase(g['grievance_id'] as String),
                ),
              Padding(
                padding: const EdgeInsets.all(8),
                child: FilledButton(
                  onPressed: () => _bulkClose(raw),
                  child: const Text('Resolve unlocked members'),
                ),
              ),
            ],
          ),
      ],
    );
  }

  Widget _directList() {
    final rows = (direct?['grievances'] as List?) ?? [];
    if (rows.isEmpty) {
      return const Center(child: Text('No sensitive, disputed, or HUMAN_QUEUE tickets.'));
    }
    return ListView(
      children: [
        for (final g in rows)
          ListTile(
            title: Text('#${g['grievance_id']}'),
            subtitle: Text(
              '${g['status']} · ${g['category_id']} · ${g['reason_code'] ?? g['routing_reason_code'] ?? '—'} · relay ${g['anon_relay_token'] ?? '—'}',
            ),
            onTap: () => _openCase(g['grievance_id'] as String),
          ),
      ],
    );
  }

  Future<void> _openCase(String grievanceId) async {
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => CasePage(token: widget.token, grievanceId: grievanceId),
    ));
    await _refresh();
  }

  Future<void> _bulkClose(Map raw) async {
    final controller = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Resolve #${raw['incident_code']}'),
        content: TextField(controller: controller, decoration: const InputDecoration(labelText: 'Resolution text')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Resolve')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await api.post('/api/officer/incidents/${raw['incident_code']}/close', {
        'resolution_text': controller.text.trim(),
      });
      await _refresh();
    } catch (exc) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(exc.toString())));
    }
  }
}

class CasePage extends StatefulWidget {
  const CasePage({super.key, required this.token, required this.grievanceId});
  final String token;
  final String grievanceId;
  @override
  State<CasePage> createState() => _CasePageState();
}

class _CasePageState extends State<CasePage> {
  Map<String, dynamic>? data;
  String? error;
  final resolution = TextEditingController();

  Api get api => Api(widget.token);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final body = await api.get('/api/officer/grievances/${widget.grievanceId}');
      setState(() {
        data = body;
        error = null;
      });
    } catch (exc) {
      setState(() => error = exc.toString());
    }
  }

  Future<void> _act(String path, [Map<String, dynamic>? body]) async {
    try {
      await api.post(path, body);
      await _load();
    } catch (exc) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(exc.toString())));
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = data;
    return Scaffold(
      appBar: AppBar(title: Text('#${widget.grievanceId}')),
      body: error != null
          ? Center(child: Text(error!))
          : d == null
              ? const Center(child: CircularProgressIndicator())
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Text('${d['status']} · ${d['category_id']} · ${d['taluka_id']} · ${d['department_id']}'),
                    Text('SLA ${d['sla_due_at'] ?? '—'} · ${d['routing_lane'] ?? ''} · ${d['reason_code'] ?? ''}'),
                    if (d['anon_relay_token'] != null) Text('Relay ${d['anon_relay_token']}'),
                    if (d['rag_badge'] != null) Chip(label: Text('${d['rag_badge']}')),
                    const SizedBox(height: 8),
                    Text(d['complaint_text']?.toString() ?? '', style: Theme.of(context).textTheme.bodyLarge),
                    if (d['draft_note'] != null) ...[
                      const SizedBox(height: 12),
                      Text('AI_LANE draft', style: Theme.of(context).textTheme.titleMedium),
                      Text('${d['draft_note']}'),
                    ],
                    const SizedBox(height: 12),
                    Text('Resolved precedents', style: Theme.of(context).textTheme.titleMedium),
                    for (final p in (d['precedents'] as List? ?? []))
                      ListTile(
                        dense: true,
                        title: Text('#${p['grievance_id']}'),
                        subtitle: Text('${p['resolution_text'] ?? p['complaint_text'] ?? ''}'),
                      ),
                    if ((d['precedents'] as List? ?? []).isEmpty) const Text('NOVEL_CASE / no public precedents'),
                    const SizedBox(height: 12),
                    Text('Incident links', style: Theme.of(context).textTheme.titleMedium),
                    for (final l in (d['incident_links'] as List? ?? []))
                      Text('${l['link_type']} · ${l['src_incident_code']} → ${l['dst_incident_code']}'),
                    const SizedBox(height: 12),
                    Text('Audit timeline', style: Theme.of(context).textTheme.titleMedium),
                    for (final a in (d['audit'] as List? ?? []))
                      Text('${a['created_at'] ?? ''} · ${a['actor_type']} · ${a['action']} · ${a['reason_code'] ?? ''}'),
                    const SizedBox(height: 16),
                    TextField(controller: resolution, decoration: const InputDecoration(labelText: 'Resolution text')),
                    const SizedBox(height: 8),
                    Wrap(spacing: 8, children: [
                      FilledButton(
                        onPressed: () => _act('/api/officer/grievances/${widget.grievanceId}/assign'),
                        child: const Text('Assign to me'),
                      ),
                      FilledButton(
                        onPressed: d['locked'] == true
                            ? null
                            : () => _act('/api/officer/grievances/${widget.grievanceId}/resolve', {
                                  'resolution_text': resolution.text.trim().isEmpty ? 'Resolved by officer' : resolution.text.trim(),
                                }),
                        child: const Text('Resolve'),
                      ),
                      OutlinedButton(
                        onPressed: d['status'] == 'DISPUTED'
                            ? () => _act('/api/officer/grievances/${widget.grievanceId}/reopen')
                            : null,
                        child: const Text('Reopen DISPUTED'),
                      ),
                    ]),
                  ],
                ),
    );
  }
}
