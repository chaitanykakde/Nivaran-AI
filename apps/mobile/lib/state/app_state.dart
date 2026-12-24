import 'package:flutter/material.dart';

import '../config.dart';
import '../i18n.dart';

/// App-wide settings: selected language and theme mode. Kept deliberately small;
/// per-session intake state lives inside the intake screen.
class AppState extends ChangeNotifier {
  LanguageOption _language = AppConfig.languages.first;
  ThemeMode _themeMode = ThemeMode.system;

  LanguageOption get language => _language;
  ThemeMode get themeMode => _themeMode;

  /// Convenience localizer bound to the current language.
  String t(String key) => Strings.of(_language.code, key);

  void setLanguage(LanguageOption option) {
    if (option.code == _language.code) return;
    _language = option;
    notifyListeners();
  }

  void setLanguageByCode(String code) {
    final match = AppConfig.languages.firstWhere(
      (l) => l.code == code,
      orElse: () => AppConfig.languages.first,
    );
    setLanguage(match);
  }

  void toggleTheme() {
    _themeMode =
        _themeMode == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
    notifyListeners();
  }
}
