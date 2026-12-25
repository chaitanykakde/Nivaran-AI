import 'package:flutter/material.dart';

import 'api.dart';
import 'widgets.dart';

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
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Wrap(spacing: 6, runSpacing: 6, children: [
                              StatusChip('${d['status']}', tone: toneForStatus('${d['status']}')),
                              StatusChip('${d['category_id']}', tone: ChipTone.info),
                              StatusChip('${d['taluka_id']}'),
                              StatusChip('${d['department_id']}'),
                              if (d['rag_badge'] != null) StatusChip('${d['rag_badge']}', tone: ChipTone.info),
                              if (d['locked'] == true) const StatusChip('LOCKED', tone: ChipTone.bad),
                            ]),
                            const SizedBox(height: 12),
                            Text('SLA ${shortTime(d['sla_due_at'])} · ${pretty(d['routing_lane'])} · ${pretty(d['reason_code'])}'),
                            if (d['anon_relay_token'] != null) Text('Relay ${d['anon_relay_token']}'),
                            const SizedBox(height: 12),
                            const SectionTitle('Citizen report'),
                            Text(pretty(d['complaint_text']), style: Theme.of(context).textTheme.bodyLarge),
                            if (d['draft_note'] != null) ...[
                              const SectionTitle('AI lane draft'),
                              Text('${d['draft_note']}'),
                            ],
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const SectionTitle('Resolved precedents'),
                            for (final p in (d['precedents'] as List? ?? []))
                              ListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text('#${(p as Map)['grievance_id']}'),
                                subtitle: Text(pretty(p['resolution_text'] ?? p['complaint_text'])),
                              ),
                            if ((d['precedents'] as List? ?? []).isEmpty) const Text('NOVEL_CASE / no public precedents'),
                            const SectionTitle('Incident links'),
                            for (final l in (d['incident_links'] as List? ?? []))
                              Text('${(l as Map)['link_type']} · ${l['src_incident_code']} → ${l['dst_incident_code']}'),
                            if ((d['incident_links'] as List? ?? []).isEmpty) const Text('No linked incidents.'),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const SectionTitle('Audit timeline'),
                            for (final a in (d['audit'] as List? ?? []))
                              ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: const Icon(Icons.timeline),
                                title: Text('${(a as Map)['actor_type']} · ${a['action']}'),
                                subtitle: Text('${shortTime(a['created_at'])} · ${pretty(a['reason_code'])}'),
                              ),
                            if ((d['audit'] as List? ?? []).isEmpty) const Text('No audit events yet.'),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const SectionTitle('Officer actions'),
                            TextField(
                              controller: resolution,
                              maxLines: 3,
                              decoration: const InputDecoration(labelText: 'Resolution text'),
                            ),
                            const SizedBox(height: 12),
                            Wrap(spacing: 8, runSpacing: 8, children: [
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
                      ),
                    ),
                  ],
                ),
    );
  }
}
