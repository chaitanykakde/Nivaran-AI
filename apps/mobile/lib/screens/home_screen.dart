import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import '../widgets/language_switcher.dart';
import 'intake_screen.dart';
import 'status_screen.dart';

/// Landing screen: brand, tagline, a prominent "speak your complaint" entry
/// point, and a secondary "track a complaint" action.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final scheme = Theme.of(context).colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: Text(
          state.t('appTitle'),
          style: const TextStyle(fontWeight: FontWeight.w800, letterSpacing: 0.2),
        ),
        actions: [
          IconButton(
            tooltip: 'Toggle theme',
            icon: Icon(state.themeMode == ThemeMode.dark
                ? Icons.light_mode_outlined
                : Icons.dark_mode_outlined),
            onPressed: () => context.read<AppState>().toggleTheme(),
          ),
          const LanguageMenuButton(),
          const SizedBox(width: 4),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 12, 24, 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const SizedBox(height: 8),
              const Center(child: LanguageSwitcher()),
              const SizedBox(height: 36),
              _hero(context, scheme),
              const SizedBox(height: 40),
              Text(
                state.t('appTagline'),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      color: scheme.onSurfaceVariant,
                      height: 1.4,
                    ),
              ),
              const SizedBox(height: 40),
              FilledButton.icon(
                onPressed: () => _open(context, const IntakeScreen()),
                icon: const Icon(Icons.mic_rounded),
                label: Text(state.t('newComplaint')),
              ),
              const SizedBox(height: 14),
              OutlinedButton.icon(
                onPressed: () => _open(context, const StatusScreen()),
                icon: const Icon(Icons.search_rounded),
                label: Text(state.t('checkStatus')),
              ),
              const SizedBox(height: 28),
              _privacyNote(context, state, scheme),
            ],
          ),
        ),
      ),
    );
  }

  Widget _hero(BuildContext context, ColorScheme scheme) {
    return Container(
      height: 180,
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [scheme.primary, scheme.tertiary],
        ),
        borderRadius: BorderRadius.circular(28),
      ),
      child: Stack(
        children: [
          Positioned(
            right: -10,
            bottom: -10,
            child: Icon(
              Icons.record_voice_over_rounded,
              size: 160,
              color: scheme.onPrimary.withValues(alpha: 0.14),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.graphic_eq_rounded,
                    color: scheme.onPrimary, size: 34),
                const SizedBox(height: 10),
                Text(
                  'Audio-first\ncitizen grievances',
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        color: scheme.onPrimary,
                        fontWeight: FontWeight.w800,
                        height: 1.15,
                      ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _privacyNote(BuildContext context, AppState state, ColorScheme scheme) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Icon(Icons.lock_outline_rounded, size: 20, color: scheme.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              state.t('noAudioStored'),
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: scheme.onSurfaceVariant,
                    height: 1.35,
                  ),
            ),
          ),
        ],
      ),
    );
  }

  void _open(BuildContext context, Widget screen) {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => screen));
  }
}
