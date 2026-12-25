import 'package:flutter/material.dart';

import 'theme.dart';

// ===========================================================================
// Shared presentation system for the Nivaran officer / admin console.
// Chips, KPI tiles, empty states, section headers, and the micro-interaction
// helpers (fade-in on load, hover lift on surfaces) plus a consistent header.
// ===========================================================================

enum ChipTone { good, warn, bad, info, accent, neutral }

/// Resolved colours for a chip tone: (background, foreground, dot).
({Color bg, Color fg}) _chipColors(ChipTone tone) {
  return switch (tone) {
    ChipTone.good => (bg: const Color(0xFFE6F6EC), fg: const Color(0xFF15663B)),
    ChipTone.warn => (bg: const Color(0xFFFBF1DC), fg: const Color(0xFF8A5A10)),
    ChipTone.bad => (bg: const Color(0xFFFCE9E9), fg: const Color(0xFF9F2222)),
    ChipTone.info => (bg: const Color(0xFFE7EDFB), fg: navy),
    ChipTone.accent => (bg: tealSoft, fg: teal),
    ChipTone.neutral => (bg: const Color(0xFFEEF1F6), fg: const Color(0xFF475569)),
  };
}

/// Best-in-class pill badge for status / SLA / category / taluka / lock / relay.
/// Consistent height, soft semantic tint, hairline border, and either a leading
/// icon or a small status dot — one coherent system, readable and never loud.
class StatusChip extends StatelessWidget {
  const StatusChip(this.label, {super.key, this.tone = ChipTone.neutral, this.icon});
  final String label;
  final ChipTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final c = _chipColors(tone);
    final showDot = icon == null && tone != ChipTone.neutral;
    return Container(
      height: 24,
      padding: EdgeInsets.fromLTRB(icon != null ? 7 : (showDot ? 8 : 10), 0, 10, 0),
      decoration: BoxDecoration(
        color: c.bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: c.fg.withValues(alpha: 0.18)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 13, color: c.fg),
            const SizedBox(width: 5),
          ] else if (showDot) ...[
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(color: c.fg, shape: BoxShape.circle),
            ),
            const SizedBox(width: 6),
          ],
          Text(
            label,
            style: TextStyle(
              color: c.fg,
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.2,
            ),
          ),
        ],
      ),
    );
  }
}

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
/// Eyebrow label, large value, optional hint, with a subtle hover lift.
class KpiCard extends StatefulWidget {
  const KpiCard({
    super.key,
    required this.label,
    required this.value,
    this.hint,
    this.icon,
    this.tone = ChipTone.info,
  });
  final String label;
  final String value;
  final String? hint;
  final IconData? icon;
  final ChipTone tone;

  @override
  State<KpiCard> createState() => _KpiCardState();
}

class _KpiCardState extends State<KpiCard> {
  bool _hover = false;

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    final lifted = _hover && !reduce;
    final accent = _chipColors(widget.tone);
    return MouseRegion(
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 160),
        curve: Curves.easeOut,
        transform: lifted ? (Matrix4.identity()..translate(0.0, -2.0)) : Matrix4.identity(),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: lifted ? navy.withValues(alpha: 0.28) : cardBorder),
          boxShadow: lifted ? cardShadowHover : cardShadow,
        ),
        padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    widget.label.toUpperCase(),
                    style: const TextStyle(
                      color: muted,
                      fontWeight: FontWeight.w700,
                      fontSize: 11,
                      letterSpacing: 0.6,
                    ),
                  ),
                ),
                if (widget.icon != null)
                  Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(
                      color: accent.bg,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Icon(widget.icon, size: 15, color: accent.fg),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              widget.value,
              style: const TextStyle(
                fontSize: 28,
                fontWeight: FontWeight.w800,
                color: ink,
                height: 1.0,
              ),
            ),
            if (widget.hint != null) ...[
              const SizedBox(height: 6),
              Text(widget.hint!, style: const TextStyle(color: muted, fontSize: 12)),
            ],
          ],
        ),
      ),
    );
  }
}

/// A white surface with a hairline border, soft shadow, and a hover lift.
/// Replaces [Card] for interactive list rows so hover feedback is consistent.
/// Provides a transparent [Material] so inner ink effects clip correctly.
class HoverLift extends StatefulWidget {
  const HoverLift({
    super.key,
    required this.child,
    this.radius = 16,
    this.margin = EdgeInsets.zero,
  });
  final Widget child;
  final double radius;
  final EdgeInsetsGeometry margin;

  @override
  State<HoverLift> createState() => _HoverLiftState();
}

class _HoverLiftState extends State<HoverLift> {
  bool _hover = false;

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    final lifted = _hover && !reduce;
    return MouseRegion(
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 160),
        curve: Curves.easeOut,
        margin: widget.margin,
        transform: lifted ? (Matrix4.identity()..translate(0.0, -2.0)) : Matrix4.identity(),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(widget.radius),
          border: Border.all(color: lifted ? navy.withValues(alpha: 0.24) : cardBorder),
          boxShadow: lifted ? cardShadowHover : cardShadow,
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(widget.radius),
          child: Material(
            type: MaterialType.transparency,
            child: widget.child,
          ),
        ),
      ),
    );
  }
}

/// Gentle fade + slide-in used to settle page content on load. Respects the
/// platform "reduce motion" setting by rendering the child immediately.
class FadeIn extends StatelessWidget {
  const FadeIn({super.key, required this.child, this.offsetY = 10, this.duration});
  final Widget child;
  final double offsetY;
  final Duration? duration;

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    if (reduce) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: duration ?? const Duration(milliseconds: 420),
      curve: Curves.easeOutCubic,
      builder: (context, t, child) => Opacity(
        opacity: t.clamp(0.0, 1.0),
        child: Transform.translate(offset: Offset(0, (1 - t) * offsetY), child: child),
      ),
      child: child,
    );
  }
}

/// A consistent government-console header: title + optional subtitle aligned,
/// a gradient ground, right-side icon actions, and a hairline base rule.
PreferredSizeWidget consoleAppBar({
  required String title,
  String? subtitle,
  List<Widget> actions = const [],
}) {
  return AppBar(
    title: FadeIn(
      offsetY: 6,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(title, style: const TextStyle(fontWeight: FontWeight.w800, height: 1.1)),
          if (subtitle != null)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(
                subtitle,
                style: const TextStyle(fontSize: 12, color: Colors.white70, fontWeight: FontWeight.w500),
              ),
            ),
        ],
      ),
    ),
    actions: [...actions, const SizedBox(width: 8)],
    flexibleSpace: const DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.centerLeft,
          end: Alignment.centerRight,
          colors: [navyDark, navy],
        ),
      ),
    ),
    bottom: PreferredSize(
      preferredSize: const Size.fromHeight(1),
      child: Container(height: 1, color: Colors.white.withValues(alpha: 0.08)),
    ),
  );
}

/// Friendly empty state for queues and lists.
class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.title, required this.body, this.icon = Icons.inbox_outlined});
  final String title;
  final String body;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: FadeIn(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: navySoft,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Icon(icon, size: 34, color: navy),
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
