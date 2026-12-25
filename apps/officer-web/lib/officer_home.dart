import 'package:flutter/material.dart';

import 'api.dart';
import 'case_page.dart';
import 'login_page.dart';
import 'theme.dart';
import 'widgets.dart';

class OfficerHome extends StatefulWidget {
  const OfficerHome({
    super.key,
    required this.token,
    required this.username,
    required this.departmentId,
    required this.role,
  });
  final String token;
  final String username;
  final String departmentId;
  final String role;
  @override
  State<OfficerHome> createState() => _OfficerHomeState();
}

class _OfficerHomeState extends State<OfficerHome> {
  int tab = 0;
  Map<String, dynamic>? incidents;
  Map<String, dynamic>? direct;
  String? error;
  String query = '';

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

  List get _incidentRows {
    final rows = (incidents?['incidents'] as List?) ?? [];
    if (query.trim().isEmpty) return rows;
    final q = query.toLowerCase();
    return rows.where((raw) {
      final map = raw as Map;
      return '${map['incident_code']} ${map['category_id']} ${map['taluka_id']}'.toLowerCase().contains(q);
    }).toList();
  }

  List get _directRows {
    final rows = (direct?['grievances'] as List?) ?? [];
    if (query.trim().isEmpty) return rows;
    final q = query.toLowerCase();
    return rows.where((raw) {
      final map = raw as Map;
      return '${map['grievance_id']} ${map['category_id']} ${map['reason_code']}'.toLowerCase().contains(q);
    }).toList();
  }

  int get _ticketCount {
    var n = 0;
    for (final raw in (incidents?['incidents'] as List?) ?? []) {
      n += ((raw as Map)['grievances'] as List? ?? []).length;
    }
    return n;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Officer operations desk', style: TextStyle(fontWeight: FontWeight.w800)),
            Text('${widget.username} · ${widget.departmentId}', style: const TextStyle(fontSize: 12, color: Colors.white70)),
          ],
        ),
        actions: [
          IconButton(onPressed: _refresh, icon: const Icon(Icons.refresh), tooltip: 'Refresh'),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () => Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => const LoginPage())),
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: error != null
          ? Center(child: Text(error!))
          : incidents == null
              ? const Center(child: CircularProgressIndicator())
              : Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 1180),
                    child: Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                      child: LayoutBuilder(builder: (context, box) {
                        final cards = [
                          KpiCard(label: 'Open incidents', value: '${((incidents?['incidents'] as List?) ?? []).length}', hint: '#INC clusters'),
                          KpiCard(label: 'Open tickets', value: '$_ticketCount', hint: 'Members in queue'),
                          KpiCard(label: 'Sensitive / direct', value: '${((direct?['grievances'] as List?) ?? []).length}', hint: 'HUMAN_QUEUE and disputes'),
                        ];
                        if (box.maxWidth < 800) {
                          return Column(children: [for (final c in cards) Padding(padding: const EdgeInsets.only(bottom: 8), child: c)]);
                        }
                        return Row(children: [for (final c in cards) Expanded(child: Padding(padding: const EdgeInsets.only(right: 8), child: c))]);
                      }),
                    ),
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 16),
                      child: TextField(
                        onChanged: (v) => setState(() => query = v),
                        decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search incident, ticket, category or taluka'),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Expanded(child: tab == 0 ? _incidentList() : _directList()),
                  ],
                    ),
                  ),
                ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (i) => setState(() => tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.hub_outlined), selectedIcon: Icon(Icons.hub), label: '#INC queue'),
          NavigationDestination(icon: Icon(Icons.privacy_tip_outlined), selectedIcon: Icon(Icons.privacy_tip), label: 'Sensitive / Direct'),
        ],
      ),
    );
  }

  Widget _incidentList() {
    final rows = _incidentRows;
    if (rows.isEmpty) {
      return const EmptyState(title: 'No open incidents', body: 'New clustered reports for this department will appear here.');
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      itemCount: rows.length,
      itemBuilder: (context, i) {
        final raw = rows[i] as Map;
        final members = (raw['grievances'] as List?) ?? [];
        return Card(
          margin: const EdgeInsets.only(bottom: 12),
          child: ExpansionTile(
            tilePadding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            leading: Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: const Color(0xFFEAF0FA),
                borderRadius: BorderRadius.circular(11),
              ),
              child: const Icon(Icons.hub_outlined, color: navy, size: 20),
            ),
            title: Text('#${raw['incident_code']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5)),
            subtitle: Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Wrap(spacing: 6, runSpacing: 6, children: [
                StatusChip('${raw['category_id']}', tone: ChipTone.info),
                StatusChip('${raw['taluka_id']}', icon: Icons.place_outlined),
                StatusChip('${raw['status']}', tone: toneForStatus('${raw['status']}')),
                StatusChip('${raw['member_count']} members', icon: Icons.groups_outlined),
                StatusChip('SLA ${shortTime(raw['sla_deadline'])}', tone: ChipTone.warn, icon: Icons.schedule),
              ]),
            ),
            children: [
              for (final g in members)
                ListTile(
                  title: Text('#${(g as Map)['grievance_id']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text('${g['status']} · ${pretty(g['routing_lane'])} · SLA ${shortTime(g['sla_due_at'])}'),
                  trailing: g['locked'] == true
                      ? const StatusChip('LOCKED', tone: ChipTone.bad, icon: Icons.lock_outline)
                      : const Icon(Icons.chevron_right, color: muted),
                  onTap: () => _openCase(g['grievance_id'] as String),
                ),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: FilledButton.icon(
                    onPressed: () => _bulkClose(raw),
                    icon: const Icon(Icons.done_all),
                    label: const Text('Resolve unlocked members'),
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _directList() {
    final rows = _directRows;
    if (rows.isEmpty) {
      return const EmptyState(title: 'No sensitive or direct tickets', body: 'Disputed, identity-hiding, and HUMAN_QUEUE cases show up on this lane.');
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      itemCount: rows.length,
      itemBuilder: (context, i) {
        final g = rows[i] as Map;
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: ListTile(
            contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            leading: Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: const Color(0xFFF4EDF8),
                borderRadius: BorderRadius.circular(11),
              ),
              child: const Icon(Icons.privacy_tip_outlined, color: Color(0xFF6D3F93), size: 20),
            ),
            title: Text('#${g['grievance_id']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
            subtitle: Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Wrap(spacing: 6, runSpacing: 6, children: [
                StatusChip('${g['status']}', tone: toneForStatus('${g['status']}')),
                StatusChip('${g['category_id']}', tone: ChipTone.info),
                StatusChip(pretty(g['reason_code'] ?? g['routing_reason_code'])),
                if (g['anon_relay_token'] != null)
                  StatusChip('relay ${g['anon_relay_token']}', tone: ChipTone.warn, icon: Icons.shield_outlined),
              ]),
            ),
            trailing: const Icon(Icons.chevron_right, color: muted),
            onTap: () => _openCase(g['grievance_id'] as String),
          ),
        );
      },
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
        content: TextField(controller: controller, maxLines: 3, decoration: const InputDecoration(labelText: 'Resolution text')),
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
