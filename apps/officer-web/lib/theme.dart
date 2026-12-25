import 'package:flutter/material.dart';

// ---------------------------------------------------------------------------
// Nivaran Officer / Super Admin console — design tokens
// A disciplined government palette: deep navy primary, a single teal accent,
// and a cool neutral surface system. Semantic colours live only on badges.
// ---------------------------------------------------------------------------

// Brand
const navy = Color(0xFF0B3A6E); // primary
const navyDark = Color(0xFF0A2E57); // deep shade for gradients / pressed
const teal = Color(0xFF0F766E); // single accent

// Text
const ink = Color(0xFF122033); // primary text
const muted = Color(0xFF647389); // secondary text
const mutedStrong = Color(0xFF475569); // table headings / labels

// Neutral surfaces
const sand = Color(0xFFF4F1EA); // legacy warm tone (kept for compatibility)
const canvas = Color(0xFFF2F5FA); // app background
const cardBorder = Color(0xFFE3E8F1); // card / input hairline
const hairline = Color(0xFFECEFF5); // dividers

ThemeData officerTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: navy,
    primary: navy,
    secondary: teal,
    surface: Colors.white,
    brightness: Brightness.light,
  );
  final base = ThemeData(colorScheme: scheme, useMaterial3: true);
  final text = base.textTheme.apply(bodyColor: ink, displayColor: ink);

  return base.copyWith(
    scaffoldBackgroundColor: canvas,
    textTheme: text,
    appBarTheme: const AppBarTheme(
      backgroundColor: navy,
      foregroundColor: Colors.white,
      elevation: 0,
      scrolledUnderElevation: 0,
      surfaceTintColor: Colors.transparent,
      centerTitle: false,
      titleTextStyle: TextStyle(
        color: Colors.white,
        fontSize: 18,
        fontWeight: FontWeight.w700,
        letterSpacing: 0.1,
      ),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      surfaceTintColor: Colors.transparent,
      shadowColor: const Color(0x14102A43),
      margin: EdgeInsets.zero,
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: cardBorder),
      ),
    ),
    dividerTheme: const DividerThemeData(color: hairline, thickness: 1, space: 1),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      isDense: true,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      hintStyle: const TextStyle(color: muted),
      labelStyle: const TextStyle(color: muted),
      floatingLabelStyle: const TextStyle(color: navy, fontWeight: FontWeight.w600),
      prefixIconColor: muted,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: cardBorder),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Color(0xFFD7DEE8)),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: navy, width: 1.6),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: navy,
        foregroundColor: Colors.white,
        disabledBackgroundColor: const Color(0xFFCBD5E1),
        disabledForegroundColor: Colors.white,
        elevation: 0,
        textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14, letterSpacing: 0.2),
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 15),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: navy,
        side: const BorderSide(color: Color(0xFFCAD4E0)),
        textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: navy,
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: const Color(0xFFE2EAF6),
      elevation: 0,
      height: 68,
      labelTextStyle: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return TextStyle(
          fontSize: 12,
          fontWeight: selected ? FontWeight.w700 : FontWeight.w600,
          color: selected ? navy : muted,
        );
      }),
      iconTheme: WidgetStateProperty.resolveWith((states) {
        final selected = states.contains(WidgetState.selected);
        return IconThemeData(color: selected ? navy : muted, size: 24);
      }),
    ),
    listTileTheme: const ListTileThemeData(
      iconColor: muted,
      titleTextStyle: TextStyle(color: ink, fontSize: 14, fontWeight: FontWeight.w600),
      subtitleTextStyle: TextStyle(color: muted, fontSize: 12.5, height: 1.35),
    ),
    expansionTileTheme: ExpansionTileThemeData(
      backgroundColor: Colors.white,
      collapsedBackgroundColor: Colors.white,
      iconColor: navy,
      collapsedIconColor: muted,
      textColor: ink,
      collapsedTextColor: ink,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      collapsedShape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    dataTableTheme: DataTableThemeData(
      headingTextStyle: const TextStyle(
        color: mutedStrong,
        fontWeight: FontWeight.w700,
        fontSize: 12.5,
        letterSpacing: 0.3,
      ),
      dataTextStyle: const TextStyle(color: ink, fontSize: 13.5),
      headingRowColor: WidgetStateProperty.all(const Color(0xFFF6F8FC)),
      dividerThickness: 1,
      horizontalMargin: 16,
      columnSpacing: 28,
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: ink,
      contentTextStyle: const TextStyle(color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}
