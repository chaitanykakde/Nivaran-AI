import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Light chat canvas + dark immersive live-voice tokens from the Stitch system.
class AppColors {
  const AppColors._();

  static const Color canvas = Color(0xFFF7F5EE);
  static const Color surface = Color(0xFFFFFFFF);
  static const Color border = Color(0xFFDDE3D8);
  static const Color indigo = Color(0xFF236354);
  static const Color indigoDeep = Color(0xFF17483E);
  static const Color indigoSoft = Color(0xFFE5F0E8);
  static const Color emerald = Color(0xFF059669);
  static const Color emeraldSoft = Color(0xFFECFDF5);
  static const Color amber = Color(0xFFD97706);
  static const Color amberSoft = Color(0xFFFEF3C7);
  static const Color rose = Color(0xFFDC2626);
  static const Color roseSoft = Color(0xFFFEE2E2);
  static const Color shield = Color(0xFF133D34);
  static const Color ink = Color(0xFF182923);
  static const Color muted = Color(0xFF53665E);
  static const Color liveTop = Color(0xFF182923);
  static const Color liveBottom = Color(0xFF133D34);
}

class AppTheme {
  const AppTheme._();

  static const double desktopBreakpoint = 768;
  static const double chatMaxWidth = 780;

  static ThemeData light({bool useGoogleFonts = true}) {
    final base = ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      colorScheme: ColorScheme.fromSeed(
        seedColor: AppColors.indigo,
        brightness: Brightness.light,
        primary: AppColors.indigo,
        surface: AppColors.surface,
      ),
      scaffoldBackgroundColor: AppColors.canvas,
    );
    final textTheme = useGoogleFonts
        ? GoogleFonts.interTextTheme(base.textTheme).copyWith(
            displayLarge: GoogleFonts.dmSerifDisplay(
                textStyle: base.textTheme.displayLarge),
            displayMedium: GoogleFonts.dmSerifDisplay(
                textStyle: base.textTheme.displayMedium),
            headlineLarge: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.headlineLarge),
            headlineMedium: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.headlineMedium),
            headlineSmall: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.headlineSmall),
            titleLarge: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.titleLarge),
            titleMedium: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.titleMedium),
            titleSmall: GoogleFonts.plusJakartaSans(
                textStyle: base.textTheme.titleSmall),
          )
        : base.textTheme;
    return base.copyWith(
      textTheme: textTheme.apply(
        fontFamilyFallback: const ['Noto Sans Devanagari', 'Inter'],
        bodyColor: AppColors.ink,
        displayColor: AppColors.ink,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(minimumSize: const Size(48, 48)),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48)),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.canvas,
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.border),
        ),
      ),
      navigationBarTheme: const NavigationBarThemeData(
        backgroundColor: AppColors.surface,
        indicatorColor: AppColors.indigoSoft,
        elevation: 0,
        surfaceTintColor: Colors.transparent,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.canvas,
        foregroundColor: AppColors.ink,
        elevation: 0,
      ),
    );
  }
}
