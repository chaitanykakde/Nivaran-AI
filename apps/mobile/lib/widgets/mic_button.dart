import 'dart:math' as math;

import 'package:flutter/material.dart';

/// Large circular microphone button with a soft pulsing ring while listening.
///
/// Purely presentational: the parent owns the [speech_to_text] recognizer and
/// toggles [listening]. The button never touches audio itself.
class MicButton extends StatefulWidget {
  const MicButton({
    super.key,
    required this.listening,
    required this.onPressed,
    this.enabled = true,
    this.size = 120,
  });

  final bool listening;
  final VoidCallback onPressed;
  final bool enabled;
  final double size;

  @override
  State<MicButton> createState() => _MicButtonState();
}

class _MicButtonState extends State<MicButton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1400),
  );

  @override
  void initState() {
    super.initState();
    if (widget.listening) _controller.repeat();
  }

  @override
  void didUpdateWidget(covariant MicButton oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.listening && !_controller.isAnimating) {
      _controller.repeat();
    } else if (!widget.listening && _controller.isAnimating) {
      _controller.stop();
      _controller.reset();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final base = widget.listening ? scheme.error : scheme.primary;

    return Semantics(
      button: true,
      label: widget.listening ? 'Stop listening' : 'Start speaking',
      child: SizedBox(
        width: widget.size + 44,
        height: widget.size + 44,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, child) {
            return CustomPaint(
              painter: widget.listening
                  ? _PulsePainter(progress: _controller.value, color: base)
                  : null,
              child: child,
            );
          },
          child: Center(
            child: Material(
              color: widget.enabled
                  ? base
                  : scheme.surfaceContainerHighest,
              shape: const CircleBorder(),
              elevation: widget.listening ? 8 : 4,
              shadowColor: base.withValues(alpha: 0.5),
              child: InkWell(
                customBorder: const CircleBorder(),
                onTap: widget.enabled ? widget.onPressed : null,
                child: SizedBox(
                  width: widget.size,
                  height: widget.size,
                  child: Icon(
                    widget.listening ? Icons.stop_rounded : Icons.mic_rounded,
                    size: widget.size * 0.42,
                    color: widget.enabled
                        ? scheme.onPrimary
                        : scheme.onSurfaceVariant,
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _PulsePainter extends CustomPainter {
  _PulsePainter({required this.progress, required this.color});

  final double progress;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final baseRadius = size.width * 0.34;
    for (var i = 0; i < 3; i++) {
      final t = (progress + i / 3) % 1.0;
      final radius = baseRadius + t * (size.width * 0.16);
      final opacity = (1.0 - t) * 0.35;
      final paint = Paint()
        ..style = PaintingStyle.fill
        ..color = color.withValues(alpha: opacity);
      canvas.drawCircle(center, radius, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _PulsePainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.color != color;
}

/// A compact three-bar equalizer used as a "listening" affordance near the
/// live transcript.
class ListeningBars extends StatefulWidget {
  const ListeningBars({super.key, this.color});

  final Color? color;

  @override
  State<ListeningBars> createState() => _ListeningBarsState();
}

class _ListeningBarsState extends State<ListeningBars>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  )..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = widget.color ?? Theme.of(context).colorScheme.primary;
    return AnimatedBuilder(
      animation: _c,
      builder: (context, _) {
        return Row(
          mainAxisSize: MainAxisSize.min,
          children: List.generate(3, (i) {
            final phase = _c.value * 2 * math.pi + i;
            final h = 8 + (math.sin(phase).abs()) * 16;
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: 2),
              child: Container(
                width: 5,
                height: h,
                decoration: BoxDecoration(
                  color: color,
                  borderRadius: BorderRadius.circular(3),
                ),
              ),
            );
          }),
        );
      },
    );
  }
}
