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
      appBar: consoleAppBar(
        title: 'Super Admin analytics',
        subtitle: '${widget.username} · read-only',
        actions: [
          IconButton(onPressed: _load, icon: const Icon(Icons.refresh), tooltip: 'Refresh data'),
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
                    child: FadeIn(
                      child: ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    LayoutBuilder(builder: (context, box) {
                      final cards = [
                        KpiCard(label: 'Grievances', value: pretty(volume['grievances']), icon: Icons.description_outlined, tone: ChipTone.info),
                        KpiCard(label: 'Incidents', value: pretty(volume['incidents']), icon: Icons.hub_outlined, tone: ChipTone.accent),
                        KpiCard(label: 'SLA breaches', value: pretty(volume['sla_breaches']), icon: Icons.schedule, tone: ChipTone.warn),
                        KpiCard(label: 'Degraded vectors', value: pretty(volume['degraded_vector']), icon: Icons.scatter_plot_outlined, tone: ChipTone.bad),
                        KpiCard(label: 'Post-closure spikes', value: pretty(d['post_closure_spikes'] ?? 0), icon: Icons.trending_up, tone: ChipTone.warn),
                      ];
                      // Responsive KPI grid: 2 cols on phones, 3 on tablets, 5 on desktop.
                      final w = box.maxWidth;
                      final cols = w < 560 ? 2 : (w < 920 ? 3 : 5);
                      const gap = 12.0;
                      final cardW = (w - gap * (cols - 1)) / cols;
                      return Wrap(
                        spacing: gap,
                        runSpacing: gap,
                        children: [for (final c in cards) SizedBox(width: cardW, child: c)],
                      );
                    }),
                    const SizedBox(height: 18),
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
            if (rows.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: Text('No data for this view.', style: TextStyle(color: muted)),
              )
            else
              LayoutBuilder(builder: (context, box) {
                // On phones a wide table would overflow — stack each row into a
                // labelled key/value card instead. Wider screens get a real table.
                if (box.maxWidth < 560) {
                  return Column(
                    children: [
                      for (var r = 0; r < rows.length; r++) ...[
                        if (r > 0) const Divider(height: 1),
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 10),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                rows[r].isNotEmpty ? rows[r].first : '—',
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14, color: ink),
                              ),
                              const SizedBox(height: 6),
                              Wrap(
                                spacing: 16,
                                runSpacing: 4,
                                children: [
                                  for (var c = 1; c < headers.length && c < rows[r].length; c++)
                                    RichText(
                                      text: TextSpan(
                                        style: const TextStyle(fontSize: 12.5, color: mutedStrong),
                                        children: [
                                          TextSpan(
                                            text: '${headers[c]}: ',
                                            style: const TextStyle(color: muted, fontWeight: FontWeight.w600),
                                          ),
                                          TextSpan(
                                            text: rows[r][c],
                                            style: const TextStyle(color: ink, fontWeight: FontWeight.w700),
                                          ),
                                        ],
                                      ),
                                    ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  );
                }
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: DataTable(
                    columns: [for (final h in headers) DataColumn(label: Text(h, style: const TextStyle(fontWeight: FontWeight.w800)))],
                    rows: [
                      for (final row in rows) DataRow(cells: [for (final cell in row) DataCell(Text(cell))]),
                    ],
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}
