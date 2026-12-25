import 'package:flutter/material.dart';

import 'api.dart';
import 'login_page.dart';
import 'theme.dart';
import 'widgets.dart';

class AnalyticsPage extends StatefulWidget {
  const AnalyticsPage({super.key, required this.token, required this.username});
  final String token;
  final String username;
  @override
  State<AnalyticsPage> createState() => _AnalyticsPageState();
}

class _AnalyticsPageState extends State<AnalyticsPage> {
  Map<String, dynamic>? data;
  String? error;

  Api get api => Api(widget.token);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final body = await api.get('/api/officer/analytics');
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
    final volume = (d?['volume'] as Map?) ?? {};
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Super Admin analytics', style: TextStyle(fontWeight: FontWeight.w800)),
            Text('${widget.username} · read-only', style: const TextStyle(fontSize: 12, color: Colors.white70)),
          ],
        ),
        actions: [
          IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () => Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => const LoginPage())),
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: error != null
          ? Center(child: Text(error!))
          : d == null
              ? const Center(child: CircularProgressIndicator())
              : Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 1180),
                    child: ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: const Color(0xFFEAF4EF),
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: const Color(0xFFCADED4)),
                      ),
                      child: Row(
                        children: [
                          Container(
                            width: 40,
                            height: 40,
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(11),
                              border: Border.all(color: const Color(0xFFCADED4)),
                            ),
                            child: const Icon(Icons.lock_outline, color: teal, size: 20),
                          ),
                          const SizedBox(width: 14),
                          const Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('Read-only console',
                                    style: TextStyle(fontWeight: FontWeight.w800, color: ink, fontSize: 15)),
                                SizedBox(height: 3),
                                Text('Writes are rejected by the API with HTTP 405. This desk has no mutate buttons.',
                                    style: TextStyle(color: mutedStrong, fontSize: 12.5, height: 1.35)),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),
                    LayoutBuilder(builder: (context, box) {
                      final cards = [
                        KpiCard(label: 'Grievances', value: pretty(volume['grievances'])),
                        KpiCard(label: 'Incidents', value: pretty(volume['incidents'])),
                        KpiCard(label: 'SLA breaches', value: pretty(volume['sla_breaches'])),
                        KpiCard(label: 'Degraded vectors', value: pretty(volume['degraded_vector'])),
                        KpiCard(label: 'Post-closure spikes', value: pretty(d['post_closure_spikes'] ?? 0)),
                      ];
                      if (box.maxWidth < 900) {
                        return Column(children: [for (final c in cards) Padding(padding: const EdgeInsets.only(bottom: 8), child: SizedBox(width: double.infinity, child: c))]);
                      }
                      return Wrap(spacing: 8, runSpacing: 8, children: [for (final c in cards) SizedBox(width: 180, child: c)]);
                    }),
                    const SizedBox(height: 16),
                    _TableCard(
                      title: 'Departments',
                      headers: const ['Dept', 'Tickets', 'SLA', 'Disputes'],
                      rows: [
                        for (final r in (d['by_department'] as List? ?? []))
                          [pretty((r as Map)['department_id']), pretty(r['n']), pretty(r['sla_breaches']), pretty(r['disputes'])],
                      ],
                    ),
                    _TableCard(
                      title: 'Talukas',
                      headers: const ['Taluka', 'Tickets'],
                      rows: [
                        for (final r in (d['by_taluka'] as List? ?? []))
                          [pretty((r as Map)['taluka_id']), pretty(r['n'])],
                      ],
                    ),
                    _TableCard(
                      title: 'Department × Taluka',
                      headers: const ['Dept', 'Taluka', 'Tickets', 'SLA'],
                      rows: [
                        for (final r in (d['dept_taluka'] as List? ?? []))
                          [pretty((r as Map)['department_id']), pretty(r['taluka_id']), pretty(r['n']), pretty(r['sla_breaches'])],
                      ],
                    ),
                    _TableCard(
                      title: 'Escalation breakdown',
                      headers: const ['Reason', 'Count'],
                      rows: [
                        for (final r in (d['escalations'] as List? ?? []))
                          [pretty((r as Map)['reason_code']), pretty(r['n'])],
                      ],
                    ),
                    _TableCard(
                      title: 'Queue health',
                      headers: const ['Status', 'Count'],
                      rows: [
                        for (final r in (d['queue_health'] as List? ?? []))
                          [pretty((r as Map)['status']), pretty(r['n'])],
                      ],
                    ),
                  ],
                    ),
                  ),
                ),
    );
  }
}

class _TableCard extends StatelessWidget {
  const _TableCard({required this.title, required this.headers, required this.rows});
  final String title;
  final List<String> headers;
  final List<List<String>> rows;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionTitle(title),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columns: [for (final h in headers) DataColumn(label: Text(h, style: const TextStyle(fontWeight: FontWeight.w800)))],
                rows: [
                  for (final row in rows) DataRow(cells: [for (final cell in row) DataCell(Text(cell))]),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
