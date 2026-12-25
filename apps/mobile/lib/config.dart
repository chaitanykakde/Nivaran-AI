import 'package:flutter/foundation.dart';

/// Environment-specific client configuration.
///
/// Override the API origin at build time:
///   flutter run --dart-define=NIVARAN_API_BASE=https://dq8boqvd8dkmu.cloudfront.net
class AppConfig {
  const AppConfig._();

  static const String apiBaseUrl = String.fromEnvironment(
    'NIVARAN_API_BASE',
    defaultValue: 'https://dq8boqvd8dkmu.cloudfront.net',
  );

  static String get channel => kIsWeb ? 'WEB' : 'APP';

  /// Intake still receives transcript text. Audio is sent only to the speech
  /// proxy for transcription and is discarded by the server.
  static const String transcriptSource = 'client_stt';

  static const Duration requestTimeout = Duration(seconds: 45);
  static const Duration speechTimeout = Duration(seconds: 30);

  static const List<LanguageOption> languages = [
    LanguageOption(code: 'en', pill: 'EN', label: 'English', speechLocale: 'en_IN'),
    LanguageOption(code: 'hi', pill: 'हिं', label: 'हिंदी', speechLocale: 'hi_IN'),
    LanguageOption(code: 'mr', pill: 'मरा', label: 'मराठी', speechLocale: 'mr_IN'),
  ];

  static const Set<String> sensitiveCategories = {
    'C010',
    'C017',
    'C018',
    'C026',
    'C030',
  };

  static const Map<String, String> departmentNames = {
    'D001': 'Roads & Buildings',
    'D002': 'Water Supply',
    'D003': 'Drainage & Sanitation',
    'D004': 'Solid Waste',
    'D005': 'Street Lighting & Electricity',
    'D006': 'Public Health',
    'D007': 'Town Planning',
    'D008': 'Encroachment',
    'D009': 'Parks & Gardens',
    'D010': 'Fire & Emergency',
    'D011': 'Traffic',
    'D012': 'Birth & Death',
    'D013': 'Tax & Revenue',
    'D014': 'Education',
    'D015': 'Women & Child',
    'D016': 'Social Welfare',
    'D017': 'Disaster Management',
    'D018': 'Animal Husbandry',
    'D019': 'General Administration',
    'D020': 'Joint Coordination',
  };
}

class LanguageOption {
  const LanguageOption({
    required this.code,
    required this.pill,
    required this.label,
    required this.speechLocale,
  });

  final String code;
  final String pill;
  final String label;
  final String speechLocale;
}
