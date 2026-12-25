import 'package:flutter/material.dart';

// ---------------------------------------------------------------------------
// Nivaran Officer / Super Admin console — design tokens
// A disciplined government palette: a deep navy primary, a single restrained
// teal accent, and a cool-neutral surface system. Semantic colour is reserved
// for status / SLA / priority badges only. White cards sit on a cool canvas
// with a hairline border and a soft, low shadow — premium but minimal.
// ---------------------------------------------------------------------------

// Brand
const navy = Color(0xFF0B3A6E); // primary
const navyDark = Color(0xFF082A52); // deep shade for gradients / pressed
const navySoft = Color(0xFFEAF0FA); // navy tint — icon chips, selection wash
const teal = Color(0xFF0F766E); // single accent
const tealSoft = Color(0xFFE2F1EF); // accent tint

// Text
const ink = Color(0xFF101B2D); // primary text
const muted = Color(0xFF64748B); // secondary text
const mutedStrong = Color(0xFF475569); // table headings / labels

// Neutral surfaces
const sand = Color(0xFFF4F1EA); // legacy warm tone (kept for compatibility)
const canvas = Color(0xFFF5F7FB); // app background
const cardBorder = Color(0xFFE4E9F2); // card / input hairline
const cardBorderStrong = Color(0xFFD7DEE8); // input resting border
const hairline = Color(0xFFEDF0F6); // dividers

// Elevation — a single soft shadow and its hover variant. Low, cool, diffuse.
const cardShadow = <BoxShadow>[
  BoxShadow(color: Color(0x0D0B2545), blurRadius: 16, offset: Offset(0, 6), spreadRadius: -6),
];
const cardShadowHover = <BoxShadow>[
  BoxShadow(color: Color(0x1A0B2545), blurRadius: 28, offset: Offset(0, 14), spreadRadius: -8),
];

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
      titleSpacing: 20,
      iconTheme: IconThemeData(color: Colors.white, size: 22),
      actionsIconTheme: IconThemeData(color: Colors.white, size: 21),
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
      hintStyle: const TextStyle(color: muted, fontWeight: FontWeight.w500),
      labelStyle: const TextStyle(color: muted),
      floatingLabelStyle: const TextStyle(color: navy, fontWeight: FontWeight.w600),
      prefixIconColor: muted,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: cardBorder),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: cardBorderStrong),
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
      ).copyWith(
        // Subtle press feedback — a touch of navy overlay on hover / press.
        overlayColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.pressed)) return Colors.white.withValues(alpha: 0.18);
          if (states.contains(WidgetState.hovered)) return Colors.white.withValues(alpha: 0.10);
          return null;
        }),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: navy,
        side: const BorderSide(color: cardBorderStrong),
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
    segmentedButtonTheme: SegmentedButtonThemeData(
      style: ButtonStyle(
        backgroundColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected) ? navy : Colors.white,
        ),
        foregroundColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected) ? Colors.white : mutedStrong,
        ),
        iconColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected) ? Colors.white : muted,
        ),
        overlayColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.hovered)) return navy.withValues(alpha: 0.06);
          return null;
        }),
        side: WidgetStateProperty.all(const BorderSide(color: cardBorderStrong)),
        textStyle: WidgetStateProperty.all(
          const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, letterSpacing: 0.1),
        ),
        padding: WidgetStateProperty.all(const EdgeInsets.symmetric(horizontal: 16, vertical: 13)),
        shape: WidgetStateProperty.all(
          RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
        ),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: navySoft,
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
      backgroundColor: Colors.transparent,
      collapsedBackgroundColor: Colors.transparent,
      iconColor: navy,
      collapsedIconColor: muted,
      textColor: ink,
      collapsedTextColor: ink,
      shape: const RoundedRectangleBorder(borderSide: BorderSide.none),
      collapsedShape: const RoundedRectangleBorder(borderSide: BorderSide.none),
    ),
    dataTableTheme: DataTableThemeData(
      headingTextStyle: const TextStyle(
        color: mutedStrong,
        fontWeight: FontWeight.w700,
        fontSize: 12,
        letterSpacing: 0.4,
      ),
      dataTextStyle: const TextStyle(color: ink, fontSize: 13.5),
      headingRowColor: WidgetStateProperty.all(const Color(0xFFF6F8FC)),
      dividerThickness: 1,
      horizontalMargin: 16,
      columnSpacing: 28,
      headingRowHeight: 44,
      dataRowMinHeight: 44,
      dataRowMaxHeight: 52,
    ),
    tooltipTheme: TooltipThemeData(
      decoration: BoxDecoration(
        color: ink.withValues(alpha: 0.95),
        borderRadius: BorderRadius.circular(8),
      ),
      textStyle: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w500),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      waitDuration: const Duration(milliseconds: 400),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: ink,
      contentTextStyle: const TextStyle(color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}
