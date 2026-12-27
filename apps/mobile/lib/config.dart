import 'package:flutter/foundation.dart';

/// Environment-specific client configuration.
///
/// Override the API origin at build time:
///   flutter run --dart-define=NIVARAN_API_BASE=https://dq8boqvd8dkmu.cloudfront.net
class AppConfig {
  const AppConfig._();

  static const String _nivaranApiBase = String.fromEnvironment('NIVARAN_API_BASE');
  static const String _apiBaseUrl = String.fromEnvironment('API_BASE_URL');

  static String get apiBaseUrl {
    if (_nivaranApiBase.isNotEmpty) return _nivaranApiBase;
    if (_apiBaseUrl.isNotEmpty) return _apiBaseUrl;
    return 'https://dq8boqvd8dkmu.cloudfront.net';
  }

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
    'D001': 'Public Works Department',
    'D002': 'Water Supply Department',
    'D003': 'Sanitation Department',
    'D004': 'Public Health Department',
    'D005': 'Electricity Distribution Department',
    'D006': 'Revenue Department',
    'D007': 'Rural Development Department',
    'D008': 'Municipal Administration',
    'D009': 'Women and Child Development Department',
    'D010': 'Social Justice Department',
    'D011': 'Education Department',
    'D012': 'Transport Department',
    'D013': 'Agriculture Department',
    'D014': 'Animal Husbandry Department',
    'D015': 'Food and Civil Supplies Department',
    'D016': 'Police / Public Safety Liaison',
    'D017': 'District Women Support Cell',
    'D018': 'District Child Protection Unit',
    'D019': 'Disaster Management Cell',
    'D020': 'District Grievance Coordination Cell',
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
