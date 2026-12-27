import 'package:flutter/material.dart';

import '../config.dart';
import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/landing/citizen_intro.dart';
import '../widgets/landing/civic_impact_sections.dart';

class CitizenLandingPage extends StatelessWidget {
  const CitizenLandingPage({
    super.key,
    required this.controller,
    required this.onSignIn,
    required this.onAnonymous,
    required this.onTrack,
    this.onBack,
  });

  final IntakeController controller;
  final VoidCallback onSignIn;
  final VoidCallback onAnonymous;
  final VoidCallback onTrack;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final t = controller.t;
    final wide = MediaQuery.sizeOf(context).width >= 768;
    final hero = CitizenHero(
        language: controller.languageCode,
        onSignIn: onSignIn,
        onAnonymous: onAnonymous,
        onTrack: onTrack);
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: SingleChildScrollView(
          key: const Key('citizen-landing'),
          padding:
              EdgeInsets.symmetric(horizontal: wide ? 48 : 18, vertical: 18),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1120),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      if (onBack != null)
                        IconButton(
                          key: const Key('landing-back'),
                          tooltip: MaterialLocalizations.of(context)
                              .backButtonTooltip,
                          onPressed: onBack,
                          icon: const Icon(Icons.arrow_back_rounded),
                        ),
                      Image.asset('assets/nwcmc-emblem.png',
                          width: 32,
                          height: 44,
                          cacheWidth: 100,
                          semanticLabel:
                              'Nanded City Municipal Corporation emblem'),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                            '${municipalName(controller.languageCode)}\n${municipalSubtitle(controller.languageCode)}',
                            style: const TextStyle(
                                color: AppColors.ink,
                                fontWeight: FontWeight.w800,
                                fontSize: 16)),
                      ),
                      PopupMenuButton<String>(
                        tooltip: t('language'),
                        onSelected: controller.setLanguage,
                        itemBuilder: (_) => [
                          for (final language in AppConfig.languages)
                            PopupMenuItem(
                                value: language.code,
                                child: Text(language.label)),
                        ],
                        child: Padding(
                          padding: const EdgeInsets.all(10),
                          child: Text(controller.languageCode.toUpperCase()),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),
                  _LandingEntrance(child: hero),
                  CitizenJourney(language: controller.languageCode),
                  CivicImpactSections(language: controller.languageCode),
                  const SizedBox(height: 24),
                  CitizenRecognition(
                    language: controller.languageCode,
                    onSignIn: onSignIn,
                    onAnonymous: onAnonymous,
                  ),
                  const SizedBox(height: 24),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _LandingEntrance extends StatelessWidget {
  const _LandingEntrance({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      curve: Curves.easeOutCubic,
      duration: const Duration(milliseconds: 360),
      child: child,
      builder: (context, value, child) => Opacity(
        opacity: value,
        child: Transform.translate(
            offset: Offset(0, (1 - value) * 8), child: child),
      ),
    );
  }
}
