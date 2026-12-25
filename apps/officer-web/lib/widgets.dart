import 'package:flutter/material.dart';

import 'theme.dart';

/// Small status / priority / SLA / sensitive badge.
/// Muted semantic fills with a hairline border for crisp definition.
class StatusChip extends StatelessWidget {
  const StatusChip(this.label, {super.key, this.tone = ChipTone.neutral, this.icon});
  final String label;
  final ChipTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (tone) {
      ChipTone.good => (const Color(0xFFE6F6EC), const Color(0xFF15663B)),
      ChipTone.warn => (const Color(0xFFFBF1DC), const Color(0xFF8A5A10)),
      ChipTone.bad => (const Color(0xFFFCE9E9), const Color(0xFF9F2222)),
      ChipTone.info => (const Color(0xFFE7EDFB), navy),
      ChipTone.neutral => (const Color(0xFFEEF1F6), const Color(0xFF475569)),
    };
    return Container(
      padding: EdgeInsets.fromLTRB(icon == null ? 10 : 8, 4.5, 10, 4.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: fg.withValues(alpha: 0.16)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 13, color: fg),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: TextStyle(color: fg, fontSize: 11.5, fontWeight: FontWeight.w700, letterSpacing: 0.2),
          ),
        ],
      ),
    );
  }
}

enum ChipTone { good, warn, bad, info, neutral }

ChipTone toneForStatus(String? status) {
  switch (status) {
    case 'RESOLVED':
    case 'CLOSED':
      return ChipTone.good;
    case 'DISPUTED':
    case 'REOPENED':
      return ChipTone.bad;
    case 'IN_REVIEW':
      return ChipTone.info;
    default:
      return ChipTone.warn;
  }
}

/// Headline metric tile used across the operations desk and analytics.
class KpiCard extends StatelessWidget {
  const KpiCard({super.key, required this.label, required this.value, this.hint});
  final String label;
  final String value;
  final String? hint;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              label.toUpperCase(),
              style: const TextStyle(
                color: muted,
                fontWeight: FontWeight.w700,
                fontSize: 11,
                letterSpacing: 0.6,
              ),
            ),
            const SizedBox(height: 10),
            Text(
              value,
              style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800, color: ink, height: 1.0),
            ),
            if (hint != null) ...[
              const SizedBox(height: 6),
              Text(hint!, style: const TextStyle(color: muted, fontSize: 12)),
            ],
          ],
        ),
      ),
    );
  }
}

/// Friendly empty state for queues and lists.
class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.title, required this.body});
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: const Color(0xFFEDF1F8),
                borderRadius: BorderRadius.circular(18),
              ),
              child: const Icon(Icons.inbox_outlined, size: 34, color: navy),
            ),
            const SizedBox(height: 16),
            Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: ink)),
            const SizedBox(height: 6),
            Text(
              body,
              textAlign: TextAlign.center,
              style: const TextStyle(color: muted, height: 1.4),
            ),
          ],
        ),
      ),
    );
  }
}

/// Eyebrow-style section header with a teal accent rule.
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10, top: 10),
      child: Row(
        children: [
          Container(
            width: 3,
            height: 14,
            decoration: BoxDecoration(color: teal, borderRadius: BorderRadius.circular(2)),
          ),
          const SizedBox(width: 8),
          Text(
            text.toUpperCase(),
            style: const TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w800,
              color: ink,
              letterSpacing: 0.6,
            ),
          ),
        ],
      ),
    );
  }
}
