import 'package:flutter/material.dart';

import '../api/models.dart';
import '../state/app_state.dart';

/// Clean summary card of the agent's understanding, shown on AWAITING_CONFIRM.
class DraftCardView extends StatelessWidget {
  const DraftCardView({super.key, required this.card, required this.state});

  final DraftCard card;
  final AppState state;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final rows = <Widget>[
      if ((card.categoryLabel ?? card.categoryId) != null)
        _row(context, Icons.category_outlined, state.t('category'),
            card.categoryLabel ?? card.categoryId!),
      if (card.responsibleDepartmentId != null)
        _row(context, Icons.account_balance_outlined, state.t('department'),
            card.responsibleDepartmentId!),
      if (_location(card).isNotEmpty)
        _row(context, Icons.place_outlined, state.t('location'),
            _location(card)),
      if (card.urgency != null)
        _row(context, Icons.priority_high_rounded, state.t('urgency'),
            _pretty(card.urgency!)),
      if (card.scrubbedSummary != null && card.scrubbedSummary!.isNotEmpty)
        _row(context, Icons.notes_outlined, state.t('summary'),
            card.scrubbedSummary!),
    ];

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.fact_check_outlined, color: scheme.primary),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    state.t('reviewTitle'),
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                ),
                if (card.isPrivate)
                  _privacyChip(context, card, state),
              ],
            ),
            const SizedBox(height: 14),
            ...rows,
          ],
        ),
      ),
    );
  }

  static String _location(DraftCard card) {
    final parts = [card.broadLocationLocality, card.broadLocationTaluka]
        .where((e) => e != null && e.isNotEmpty)
        .cast<String>();
    return parts.join(', ');
  }

  static String _pretty(String enumValue) {
    if (enumValue.isEmpty) return enumValue;
    return enumValue[0].toUpperCase() + enumValue.substring(1).toLowerCase();
  }

  Widget _privacyChip(BuildContext context, DraftCard card, AppState state) {
    final scheme = Theme.of(context).colorScheme;
    return Chip(
      visualDensity: VisualDensity.compact,
      avatar: Icon(Icons.shield_outlined, size: 16, color: scheme.primary),
      label: Text(card.anonRelayToken ?? state.t('privacyRequested')),
      labelStyle: Theme.of(context).textTheme.labelSmall,
      backgroundColor: scheme.primaryContainer.withValues(alpha: 0.5),
      side: BorderSide.none,
    );
  }

  Widget _row(
      BuildContext context, IconData icon, String label, String value) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: scheme.onSurfaceVariant),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: Theme.of(context).textTheme.labelSmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 2),
                Text(
                  value,
                  style: Theme.of(context)
                      .textTheme
                      .bodyMedium
                      ?.copyWith(fontWeight: FontWeight.w500),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
