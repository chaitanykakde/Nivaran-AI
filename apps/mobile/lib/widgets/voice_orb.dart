import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../state/intake_controller.dart';
import '../theme.dart';

class VoiceOrb extends StatefulWidget {
  const VoiceOrb({
    super.key,
    required this.phase,
    required this.level,
    required this.onTap,
  });

  final LivePhase phase;
  final double level;
  final VoidCallback onTap;

  @override
  State<VoiceOrb> createState() => _VoiceOrbState();
}

class _VoiceOrbState extends State<VoiceOrb> with SingleTickerProviderStateMixin {
  late final AnimationController _tick;

  @override
  void initState() {
    super.initState();
    _tick = AnimationController(vsync: this, duration: const Duration(seconds: 3))
      ..repeat();
  }

  @override
  void dispose() {
    _tick.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: widget.onTap,
      child: AnimatedBuilder(
        animation: _tick,
        builder: (context, _) {
          return CustomPaint(
            size: const Size(220, 220),
            painter: _OrbPainter(
              t: _tick.value,
              level: widget.level,
              phase: widget.phase,
            ),
          );
        },
      ),
    );
  }
}

class _OrbPainter extends CustomPainter {
  _OrbPainter({required this.t, required this.level, required this.phase});

  final double t;
  final double level;
  final LivePhase phase;

  @override
  void paint(Canvas canvas, Size size) {
    final c = Offset(size.width / 2, size.height / 2);
    final pulse = 0.55 + 0.45 * math.sin(t * math.pi * 2);
    final amp = (0.18 + level * 0.55 + (phase == LivePhase.speaking ? 0.2 : 0)) * pulse;
    final glow = Paint()
      ..shader = RadialGradient(
        colors: [
          const Color(0xFF818CF8).withValues(alpha: 0.45),
          const Color(0xFF22D3EE).withValues(alpha: 0.08),
          Colors.transparent,
        ],
      ).createShader(Rect.fromCircle(center: c, radius: 110));
    canvas.drawCircle(c, 108, glow);

    for (var i = 0; i < 3; i++) {
      final r = 48.0 + i * 22 + amp * 18;
      final ring = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.6
        ..color = Color.lerp(
          const Color(0xFF818CF8),
          const Color(0xFF67E8F9),
          i / 3,
        )!
            .withValues(alpha: 0.35 + amp * 0.4);
      canvas.drawCircle(c, r, ring);
    }

    final core = Paint()
      ..shader = const RadialGradient(
        colors: [Color(0xFFE0E7FF), Color(0xFF4F46E5), Color(0xFF1E1B4B)],
      ).createShader(Rect.fromCircle(center: c, radius: 46));
    canvas.drawCircle(c, 46 + amp * 8, core);

    final wave = Paint()
      ..color = Colors.white
      ..strokeWidth = 2.4
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    final path = Path();
    for (var x = -28.0; x <= 28.0; x += 2) {
      final y = math.sin((x / 8) + t * math.pi * 4) * (8 + amp * 16);
      if (x == -28) {
        path.moveTo(c.dx + x, c.dy + y);
      } else {
        path.lineTo(c.dx + x, c.dy + y);
      }
    }
    canvas.drawPath(path, wave);
  }

  @override
  bool shouldRepaint(covariant _OrbPainter oldDelegate) =>
      oldDelegate.t != t || oldDelegate.level != level || oldDelegate.phase != phase;
}

class LiveBackdrop extends StatelessWidget {
  const LiveBackdrop({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [AppColors.liveTop, AppColors.liveBottom],
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            top: -40,
            left: -20,
            child: _blob(const Color(0x664F46E5), 220),
          ),
          Positioned(
            bottom: 80,
            right: -30,
            child: _blob(const Color(0x4422D3EE), 180),
          ),
          child,
        ],
      ),
    );
  }

  Widget _blob(Color color, double size) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: color,
        boxShadow: [BoxShadow(color: color, blurRadius: 80, spreadRadius: 20)],
      ),
    );
  }
}
