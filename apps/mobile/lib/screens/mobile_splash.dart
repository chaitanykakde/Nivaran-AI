import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/landing/citizen_intro.dart';

/// Phone-only opening screen. The website skips this and opens its own flow.
class MobileSplashGate extends StatefulWidget {
  const MobileSplashGate({
    super.key,
    required this.enabled,
    required this.child,
  });

  final bool enabled;
  final Widget child;

  @override
  State<MobileSplashGate> createState() => _MobileSplashGateState();
}

class _MobileSplashGateState extends State<MobileSplashGate>
    with SingleTickerProviderStateMixin {
  static const _hold = Duration(milliseconds: 2800);

  AnimationController? _motion;
  bool _visible = false;

  @override
  void initState() {
    super.initState();
    if (!widget.enabled) return;
    _visible = true;
    _motion = AnimationController(vsync: this, duration: _hold)
      ..addStatusListener((status) {
        if (status == AnimationStatus.completed && mounted) {
          setState(() => _visible = false);
        }
      })
      ..forward();
  }

  @override
  void dispose() {
    _motion?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!_visible || _motion == null) return widget.child;
    return Stack(
      fit: StackFit.expand,
      children: [
        widget.child,
        AbsorbPointer(
          child: FadeTransition(
            opacity: Tween<double>(begin: 1, end: 0).animate(
              CurvedAnimation(
                parent: _motion!,
                curve: const Interval(0.88, 1, curve: Curves.easeIn),
              ),
            ),
            child: _SplashFace(motion: _motion!),
          ),
        ),
      ],
    );
  }
}

class _SplashFace extends StatelessWidget {
  const _SplashFace({required this.motion});

  final Animation<double> motion;

  @override
  Widget build(BuildContext context) {
    final language = context.watch<IntakeController>().languageCode;
    final reduceMotion = MediaQuery.disableAnimationsOf(context);

    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Material(
        key: const Key('mobile-splash'),
        color: AppColors.indigoDeep,
        child: SafeArea(
          child: AnimatedBuilder(
            animation: motion,
            builder: (context, _) {
              final t = reduceMotion ? 1.0 : motion.value;
              final emblemIn = Curves.easeOutBack.transform(
                  (t / 0.34).clamp(0.0, 1.0));
              final titleIn = Curves.easeOutCubic.transform(
                  ((t - 0.16) / 0.22).clamp(0.0, 1.0));
              final markIn = Curves.easeOutCubic.transform(
                  ((t - 0.30) / 0.22).clamp(0.0, 1.0));
              final line = Curves.easeInOut.transform(
                  ((t - 0.12) / 0.74).clamp(0.0, 1.0));
              final breathe = reduceMotion
                  ? 1.0
                  : 1 + 0.035 * (0.5 - (0.5 - ((t * 3) % 1)).abs()) * 2;

              return Padding(
                padding: const EdgeInsets.symmetric(horizontal: 32),
                child: Column(
                  children: [
                    const Spacer(flex: 3),
                    SizedBox(
                      width: 220,
                      height: 220,
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          if (!reduceMotion) ...[
                            _PulseRing(progress: (t * 2) % 1),
                            _PulseRing(progress: ((t * 2) + 0.5) % 1),
                          ],
                          Opacity(
                            opacity: emblemIn.clamp(0.0, 1.0),
                            child: Transform.scale(
                              scale: (0.55 + 0.45 * emblemIn) * breathe,
                              child: Container(
                                width: 132,
                                height: 132,
                                padding: const EdgeInsets.all(16),
                                decoration: BoxDecoration(
                                  color: const Color(0xFFF7F5EE),
                                  shape: BoxShape.circle,
                                  boxShadow: [
                                    BoxShadow(
                                      color:
                                          Colors.black.withValues(alpha: 0.18),
                                      blurRadius: 28,
                                      offset: const Offset(0, 12),
                                    ),
                                  ],
                                ),
                                child: Image.asset(
                                  'assets/nwcmc-emblem.png',
                                  fit: BoxFit.contain,
                                  semanticLabel:
                                      'Nanded City Municipal Corporation emblem',
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 8),
                    Opacity(
                      opacity: titleIn,
                      child: Transform.translate(
                        offset: Offset(0, 18 * (1 - titleIn)),
                        child: Column(
                          children: [
                            Text(
                              municipalName(language),
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 28,
                                height: 1.1,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              municipalSubtitle(language),
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                color: Color(0xFFD5E6DC),
                                fontSize: 14,
                                height: 1.3,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 22),
                    Opacity(
                      opacity: markIn,
                      child: Transform.translate(
                        offset: Offset(0, 16 * (1 - markIn)),
                        child: Column(
                          children: [
                            Text(
                              citizenCopy(
                                language,
                                'Nivaran',
                                'निवारण',
                                'निवारण',
                              ),
                              style: const TextStyle(
                                color: Color(0xFFF3CB76),
                                fontSize: 18,
                                fontWeight: FontWeight.w700,
                                letterSpacing: 0.4,
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              citizenCopy(
                                language,
                                'Citizen grievance portal',
                                'नागरिक शिकायत पोर्टल',
                                'नागरिक तक्रार पोर्टल',
                              ),
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                color: Color(0xFFD5E6DC),
                                fontSize: 13,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const Spacer(flex: 4),
                    SizedBox(
                      width: 168,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(99),
                        child: LinearProgressIndicator(
                          value: reduceMotion ? null : line,
                          minHeight: 4,
                          backgroundColor: const Color(0x33FFFFFF),
                          color: const Color(0xFFF3CB76),
                        ),
                      ),
                    ),
                    const SizedBox(height: 36),
                  ],
                ),
              );
            },
          ),
        ),
      ),
    );
  }
}

class _PulseRing extends StatelessWidget {
  const _PulseRing({required this.progress});

  final double progress;

  @override
  Widget build(BuildContext context) {
    final size = 132 + progress * 78;
    return Opacity(
      opacity: (1 - progress) * 0.55,
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          border: Border.all(color: const Color(0xFFF3CB76), width: 1.6),
        ),
      ),
    );
  }
}
