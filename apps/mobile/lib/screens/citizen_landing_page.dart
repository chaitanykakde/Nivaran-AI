import 'package:flutter/material.dart';

import '../config.dart';
import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/brand.dart';

class CitizenLandingPage extends StatelessWidget {
  const CitizenLandingPage({
    super.key,
    required this.controller,
    required this.onSignIn,
    required this.onAnonymous,
    required this.onTrack,
  });

  final IntakeController controller;
  final VoidCallback onSignIn;
  final VoidCallback onAnonymous;
  final VoidCallback onTrack;

  @override
  Widget build(BuildContext context) {
    final t = controller.t;
    final wide = MediaQuery.sizeOf(context).width >= 768;
    final copy = Padding(
      padding: EdgeInsets.all(wide ? 44 : 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(t('landingDistrict'),
              style: const TextStyle(
                  color: Color(0xFFF3CB76), fontWeight: FontWeight.w700)),
          const SizedBox(height: 12),
          Text(t('landingTitle'),
              style: TextStyle(
                color: Colors.white,
                fontSize: wide ? 52 : 36,
                fontFamily:
                    Theme.of(context).textTheme.displayLarge?.fontFamily,
                fontWeight: FontWeight.w800,
                height: 1.12,
              )),
          const SizedBox(height: 16),
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: Text(t('landingIntro'),
                style: const TextStyle(
                    color: Color(0xFFDCF1EA), fontSize: 16, height: 1.55)),
          ),
          const SizedBox(height: 24),
          Wrap(
            spacing: 12,
            runSpacing: 10,
            children: [
              FilledButton.icon(
                key: const Key('citizen-sign-in'),
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFFF3CB76),
                  foregroundColor: const Color(0xFF102F2C),
                ),
                onPressed: onSignIn,
                icon: const Icon(Icons.login_rounded),
                label: Text(t('signIn')),
              ),
              OutlinedButton(
                key: const Key('continue-anonymously'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: const BorderSide(color: Color(0xFFC1DAD2)),
                ),
                onPressed: onAnonymous,
                child: Text(t('continueAnonymously')),
              ),
              TextButton.icon(
                style: TextButton.styleFrom(foregroundColor: Colors.white),
                onPressed: onTrack,
                icon: const Icon(Icons.search),
                label: Text(t('track')),
              ),
            ],
          ),
        ],
      ),
    );
    final street = Image.asset(
      'assets/civic-street.jpg',
      fit: BoxFit.cover,
      alignment: Alignment.centerRight,
      excludeFromSemantics: true,
    );
    final hero = ClipRRect(
      borderRadius: BorderRadius.circular(24),
      child: ColoredBox(
        color: const Color(0xFF133D34),
        child: wide
            ? IntrinsicHeight(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Expanded(flex: 6, child: copy),
                    Expanded(flex: 4, child: street),
                  ],
                ),
              )
            : Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [copy, SizedBox(height: 180, child: street)],
              ),
      ),
    );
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
                      const BrandMark(size: 38),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(t('appTitle'),
                            style: const TextStyle(
                                color: AppColors.ink,
                                fontWeight: FontWeight.w800,
                                fontSize: 18)),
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
                  const SizedBox(height: 30),
                  Text(t('landingProcess'),
                      style: Theme.of(context)
                          .textTheme
                          .displayMedium
                          ?.copyWith(fontSize: wide ? 35 : 28)),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 12,
                    runSpacing: 12,
                    children: [
                      for (final (icon, title, body) in [
                        (
                          Icons.edit_location_alt_outlined,
                          'landingReport',
                          'landingReportBody'
                        ),
                        (
                          Icons.account_tree_outlined,
                          'landingRoute',
                          'landingRouteBody'
                        ),
                        (
                          Icons.fact_check_outlined,
                          'landingTrack',
                          'landingTrackBody'
                        ),
                      ])
                        SizedBox(
                          width: wide
                              ? ((MediaQuery.sizeOf(context).width - 96)
                                          .clamp(0, 1120) -
                                      24) /
                                  3
                              : double.infinity,
                          child: _LandingCard(
                              icon: icon, title: t(title), body: t(body)),
                        ),
                    ],
                  ),
                  const SizedBox(height: 20),
                  _LandingCard(
                    icon: Icons.water_drop_outlined,
                    title: t('landingExample'),
                    body: t('landingExampleBody'),
                  ),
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

class _LandingCard extends StatelessWidget {
  const _LandingCard(
      {required this.icon, required this.title, required this.body});

  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) => DecoratedBox(
        decoration: BoxDecoration(
          color: Colors.white,
          border: Border.all(color: const Color(0xFFDDE3D9)),
          borderRadius: BorderRadius.circular(18),
        ),
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, color: const Color(0xFF174842)),
              const SizedBox(height: 10),
              Text(title,
                  style: const TextStyle(
                      fontWeight: FontWeight.w800, fontSize: 17)),
              const SizedBox(height: 6),
              Text(body,
                  style: const TextStyle(color: AppColors.muted, height: 1.5)),
            ],
          ),
        ),
      );
}
