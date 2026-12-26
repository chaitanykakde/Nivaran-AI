import 'package:flutter/material.dart';

import 'api.dart';
import 'theme.dart';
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
      appBar: consoleAppBar(
        title: '#${widget.grievanceId}',
        subtitle: d == null ? 'Loading case…' : 'Grievance case file',
      ),
      body: error != null
          ? Center(child: Text(error!))
          : d == null
              ? const Center(child: CircularProgressIndicator())
              : Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 880),
                    child: FadeIn(
                      child: ListView(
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
                              if (d['incident_code'] != null)
                                StatusChip('#${d['incident_code']}', tone: ChipTone.info, icon: Icons.layers_outlined),
                              StatusChip('${d['category_id']}', tone: ChipTone.info),
                              StatusChip('${d['taluka_id']}', icon: Icons.place_outlined),
                              StatusChip('${d['department_id']}', icon: Icons.apartment_outlined),
                              if (d['rag_badge'] != null) StatusChip('${d['rag_badge']}', tone: ChipTone.info),
                              if (d['locked'] == true) const StatusChip('LOCKED', tone: ChipTone.bad, icon: Icons.lock_outline),
                            ]),
                            const SizedBox(height: 14),
                            Row(
                              children: [
                                const Icon(Icons.schedule, size: 15, color: muted),
                                const SizedBox(width: 6),
                                Expanded(
                                  child: Text(
                                    'SLA ${shortTime(d['sla_due_at'])}  ·  ${pretty(d['routing_lane'])}  ·  ${pretty(d['reason_code'])}',
                                    style: const TextStyle(color: mutedStrong, fontSize: 13, fontWeight: FontWeight.w500),
                                  ),
                                ),
                              ],
                            ),
                            if (d['nearby_landmark'] != null || d['locality'] != null) ...[
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  const Icon(Icons.location_on_outlined, size: 15, color: muted),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      pretty(d['nearby_landmark'] ?? d['locality']),
                                      style: const TextStyle(color: mutedStrong, fontSize: 13),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                            if (d['anon_relay_token'] != null) ...[
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  const Icon(Icons.shield_outlined, size: 15, color: muted),
                                  const SizedBox(width: 6),
                                  Text('Relay ${d['anon_relay_token']}',
                                      style: const TextStyle(color: mutedStrong, fontSize: 13, fontWeight: FontWeight.w500)),
                                ],
                              ),
                            ],
                            if (d['explanation'] is Map) ...[
                              const SizedBox(height: 12),
                              const SectionTitle('Why it is here'),
                              Text('${d['explanation']['department_reason']} ${d['explanation']['handling_reason']}'),
                            ],
                            const SizedBox(height: 12),
                            const SectionTitle('Citizen report'),
                            Text(pretty(d['complaint_text']), style: Theme.of(context).textTheme.bodyLarge),
                            if ((d['attachments'] as List? ?? []).isNotEmpty) ...[
                              const SizedBox(height: 12),
                              SectionTitle('Citizen photos (${(d['attachments'] as List).length})'),
                              const SizedBox(height: 6),
                              Wrap(
                                spacing: 10,
                                runSpacing: 10,
                                children: [
                                  for (final raw in (d['attachments'] as List))
                                    Builder(builder: (context) {
                                      final att = raw as Map;
                                      final preview = '${att['preview_url'] ?? ''}';
                                      final url = preview.startsWith('http')
                                          ? preview
                                          : '$apiBase$preview';
                                      final headers = {'Authorization': 'Bearer ${widget.token}'};
                                      return InkWell(
                                        onTap: () => showDialog<void>(
                                          context: context,
                                          builder: (ctx) => Dialog(
                                            child: InteractiveViewer(
                                              child: Image.network(url, headers: headers, fit: BoxFit.contain),
                                            ),
                                          ),
                                        ),
                                        child: ClipRRect(
                                          borderRadius: BorderRadius.circular(10),
                                          child: Image.network(
                                            url,
                                            headers: headers,
                                            width: 130,
                                            height: 98,
                                            fit: BoxFit.cover,
                                            errorBuilder: (_, __, ___) => Container(
                                              width: 130,
                                              height: 98,
                                              color: const Color(0xFFE2E8F0),
                                              child: const Icon(Icons.broken_image_outlined),
                                            ),
                                          ),
                                        ),
                                      );
                                    }),
                                ],
                              ),
                            ],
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
                                title: Text(
                                  '#${(p as Map)['grievance_id']}'
                                  '${p['similarity'] != null ? '  ·  ${((p['similarity'] as num) * 100).round()}% match' : ''}',
                                ),
                                subtitle: Text(pretty(p['resolution_text'] ?? p['complaint_text'])),
                              ),
                            if ((d['precedents'] as List? ?? []).isEmpty)
                              const Text('NOVEL_CASE / no public precedents', style: TextStyle(color: muted)),
                            const SectionTitle('Incident links'),
                            for (final l in (d['incident_links'] as List? ?? []))
                              Text('${(l as Map)['link_type']} · ${l['src_incident_code']} → ${l['dst_incident_code']}'),
                            if ((d['incident_links'] as List? ?? []).isEmpty)
                              const Text('No linked incidents.', style: TextStyle(color: muted)),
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
                            if ((d['audit'] as List? ?? []).isEmpty)
                              const Text('No audit events yet.', style: TextStyle(color: muted)),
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
                    ),
                  ),
                ),
    );
  }
}
