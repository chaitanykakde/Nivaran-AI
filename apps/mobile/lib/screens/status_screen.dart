import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../state/app_state.dart';

/// Track a grievance by its #GRV id and give Confirm / Dispute feedback.
class StatusScreen extends StatefulWidget {
  const StatusScreen({super.key});

  @override
  State<StatusScreen> createState() => _StatusScreenState();
}

class _StatusScreenState extends State<StatusScreen> {
  final ApiClient _api = ApiClient();
  final TextEditingController _idController = TextEditingController();
  final TextEditingController _receiptController = TextEditingController();
  final TextEditingController _noteController = TextEditingController();

  GrievanceStatus? _result;
  bool _busy = false;
  bool _feedbackSent = false;
  String? _error;

  @override
  void dispose() {
    _api.close();
    _idController.dispose();
    _receiptController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  AppState get _state => context.read<AppState>();
  String _t(String k) => _state.t(k);

  Future<void> _lookup() async {
    final id = _idController.text.trim();
    if (id.isEmpty) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
      _result = null;
      _feedbackSent = false;
    });
    try {
      final res = await _api.getGrievance(id);
      if (!mounted) return;
      setState(() => _result = res);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.statusCode == 404
          ? 'No complaint found with that ticket number.'
          : e.message);
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = 'Could not look up that ticket. Try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _feedback(String decision) async {
    final result = _result;
    if (result == null) return;
    final receipt = _receiptController.text.trim();
    if (receipt.isEmpty) {
      _snack(_t('needReceipt'));
      return;
    }
    setState(() => _busy = true);
    try {
      await _api.sendFeedback(
        grievanceId: result.grievanceId,
        decision: decision,
        receiptToken: receipt,
        note: _noteController.text.trim(),
      );
      if (!mounted) return;
      setState(() => _feedbackSent = true);
      _snack(_t('feedbackThanks'));
    } on ApiException catch (e) {
      _snack(e.message);
    } catch (_) {
      _snack('Could not send feedback. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    return Scaffold(
      appBar: AppBar(title: Text(state.t('statusTitle'))),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextField(
                controller: _idController,
                textInputAction: TextInputAction.search,
                onSubmitted: (_) => _lookup(),
                decoration: InputDecoration(
                  hintText: state.t('enterGrvId'),
                  prefixIcon: const Icon(Icons.confirmation_number_outlined),
                ),
              ),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: _busy ? null : _lookup,
                icon: _busy
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.search_rounded),
                label: Text(state.t('lookup')),
              ),
              const SizedBox(height: 20),
              if (_error != null) _errorBox(state),
              if (_result != null) _resultView(state, _result!),
            ],
          ),
        ),
      ),
    );
  }

  Widget _errorBox(AppState state) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: scheme.errorContainer.withValues(alpha: 0.4),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Icon(Icons.error_outline_rounded, color: scheme.error),
          const SizedBox(width: 10),
          Expanded(child: Text(_error!)),
        ],
      ),
    );
  }

  Widget _resultView(AppState state, GrievanceStatus g) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        g.grievanceId,
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w800,
                              letterSpacing: 0.4,
                            ),
                      ),
                    ),
                    _StatusChip(status: g.status),
                  ],
                ),
                const Divider(height: 24),
                if ((g.categoryLabel ?? g.categoryId) != null)
                  _row(state.t('category'), g.categoryLabel ?? g.categoryId!),
                if (g.responsibleDepartmentId != null)
                  _row(state.t('department'), g.responsibleDepartmentId!),
                if (g.broadLocationTaluka != null)
                  _row(state.t('location'), g.broadLocationTaluka!),
                if (g.priority != null)
                  _row(state.t('priority'), _pretty(g.priority!)),
                if (g.submittedAt != null)
                  _row(state.t('submittedAt'), _date(g.submittedAt!)),
                if (g.scrubbedSummary != null && g.scrubbedSummary!.isNotEmpty)
                  _row(state.t('summary'), g.scrubbedSummary!),
              ],
            ),
          ),
        ),
        const SizedBox(height: 20),
        if (_feedbackSent)
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: scheme.primaryContainer.withValues(alpha: 0.4),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                Icon(Icons.verified_rounded, color: scheme.primary),
                const SizedBox(width: 10),
                Expanded(child: Text(state.t('feedbackThanks'))),
              ],
            ),
          )
        else
          _feedbackSection(state),
      ],
    );
  }

  Widget _feedbackSection(AppState state) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          state.t('feedbackTitle'),
          style: Theme.of(context)
              .textTheme
              .titleSmall
              ?.copyWith(fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _receiptController,
          decoration: InputDecoration(
            hintText: state.t('receiptLabel'),
            prefixIcon: const Icon(Icons.vpn_key_outlined),
          ),
        ),
        const SizedBox(height: 10),
        TextField(
          controller: _noteController,
          minLines: 1,
          maxLines: 3,
          decoration: InputDecoration(
            hintText: state.t('feedbackNoteHint'),
            prefixIcon: const Icon(Icons.edit_note_rounded),
          ),
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: _busy ? null : () => _feedback('CONFIRM'),
                icon: const Icon(Icons.thumb_up_alt_outlined),
                label: Text(state.t('confirmResolved')),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _busy ? null : () => _feedback('DISPUTE'),
                icon: const Icon(Icons.flag_outlined),
                label: Text(state.t('dispute')),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _row(String label, String value) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 110,
            child: Text(
              label,
              style: Theme.of(context).textTheme.labelMedium?.copyWith(
                    color: scheme.onSurfaceVariant,
                  ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: Theme.of(context)
                  .textTheme
                  .bodyMedium
                  ?.copyWith(fontWeight: FontWeight.w500),
            ),
          ),
        ],
      ),
    );
  }

  static String _pretty(String v) =>
      v.isEmpty ? v : v[0].toUpperCase() + v.substring(1).toLowerCase();

  static String _date(DateTime d) {
    final local = d.toLocal();
    final y = local.year.toString().padLeft(4, '0');
    final m = local.month.toString().padLeft(2, '0');
    final day = local.day.toString().padLeft(2, '0');
    final hh = local.hour.toString().padLeft(2, '0');
    final mm = local.minute.toString().padLeft(2, '0');
    return '$y-$m-$day $hh:$mm';
  }
}

/// Colored chip reflecting the grievance lifecycle status.
class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.status});
  final String status;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final (Color bg, Color fg, IconData icon) = switch (status) {
      'RESOLVED' => (scheme.primaryContainer, scheme.onPrimaryContainer,
          Icons.check_circle_outline_rounded),
      'IN_REVIEW' => (scheme.tertiaryContainer, scheme.onTertiaryContainer,
          Icons.hourglass_bottom_rounded),
      'DISPUTED' => (scheme.errorContainer, scheme.onErrorContainer,
          Icons.flag_rounded),
      'CLOSED' => (scheme.surfaceContainerHighest, scheme.onSurfaceVariant,
          Icons.lock_outline_rounded),
      _ => (scheme.secondaryContainer, scheme.onSecondaryContainer,
          Icons.inbox_rounded),
    };
    return Chip(
      visualDensity: VisualDensity.compact,
      backgroundColor: bg,
      side: BorderSide.none,
      avatar: Icon(icon, size: 16, color: fg),
      label: Text(
        _label(status),
        style: TextStyle(color: fg, fontWeight: FontWeight.w600, fontSize: 12),
      ),
    );
  }

  static String _label(String s) => s
      .split('_')
      .map((w) => w.isEmpty ? w : w[0] + w.substring(1).toLowerCase())
      .join(' ');
}
