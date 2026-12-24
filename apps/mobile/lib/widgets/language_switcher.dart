import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../state/app_state.dart';

/// Segmented language switcher (English / हिंदी / मराठी) that updates the
/// app-wide [AppState]. The chosen language sets both the UI strings and the
/// speech locale, and is sent to the API as `language_code`.
class LanguageSwitcher extends StatelessWidget {
  const LanguageSwitcher({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    return SegmentedButton<String>(
      style: ButtonStyle(
        visualDensity: VisualDensity.compact,
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      ),
      segments: [
        for (final lang in AppConfig.languages)
          ButtonSegment<String>(value: lang.code, label: Text(lang.label)),
      ],
      selected: {state.language.code},
      showSelectedIcon: false,
      onSelectionChanged: (sel) {
        if (sel.isNotEmpty) {
          context.read<AppState>().setLanguageByCode(sel.first);
        }
      },
    );
  }
}

/// Compact popup variant for use inside an AppBar actions row.
class LanguageMenuButton extends StatelessWidget {
  const LanguageMenuButton({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    return PopupMenuButton<String>(
      tooltip: state.t('language'),
      icon: const Icon(Icons.translate_rounded),
      initialValue: state.language.code,
      onSelected: (code) => context.read<AppState>().setLanguageByCode(code),
      itemBuilder: (context) => [
        for (final lang in AppConfig.languages)
          PopupMenuItem<String>(value: lang.code, child: Text(lang.label)),
      ],
    );
  }
}
