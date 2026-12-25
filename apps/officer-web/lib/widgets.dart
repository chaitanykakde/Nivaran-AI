import 'package:flutter/material.dart';

import 'theme.dart';

class StatusChip extends StatelessWidget {
  const StatusChip(this.label, {super.key, this.tone = ChipTone.neutral});
  final String label;
  final ChipTone tone;

  @override
  Widget build(BuildContext context) {
    final colors = switch (tone) {
      ChipTone.good => (const Color(0xFFDCFCE7), const Color(0xFF166534)),
      ChipTone.warn => (const Color(0xFFFEF3C7), const Color(0xFF92400E)),
      ChipTone.bad => (const Color(0xFFFEE2E2), const Color(0xFF991B1B)),
      ChipTone.info => (const Color(0xFFE0E7FF), navy),
      ChipTone.neutral => (const Color(0xFFF1F5F9), const Color(0xFF334155)),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: colors.$1, borderRadius: BorderRadius.circular(999)),
      child: Text(label, style: TextStyle(color: colors.$2, fontSize: 12, fontWeight: FontWeight.w700)),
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

class KpiCard extends StatelessWidget {
  const KpiCard({super.key, required this.label, required this.value, this.hint});
  final String label;
  final String value;
  final String? hint;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: const TextStyle(color: Color(0xFF64748B), fontWeight: FontWeight.w600, fontSize: 12)),
            const SizedBox(height: 8),
            Text(value, style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800, color: ink)),
            if (hint != null) ...[
              const SizedBox(height: 4),
              Text(hint!, style: const TextStyle(color: Color(0xFF64748B), fontSize: 12)),
            ],
          ],
        ),
      ),
    );
  }
}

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
            const Icon(Icons.inbox_outlined, size: 42, color: navy),
            const SizedBox(height: 12),
            Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(body, textAlign: TextAlign.center, style: const TextStyle(color: Color(0xFF64748B))),
          ],
        ),
      ),
    );
  }
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10, top: 8),
      child: Text(text, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: ink)),
    );
  }
}
