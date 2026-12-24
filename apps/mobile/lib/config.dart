/// App-wide configuration constants for the Nivaran AI mobile client.
///
/// Everything environment-specific lives here so the app can be re-pointed at a
/// different backend without touching feature code. The API base URL can be
/// overridden at build/run time with:
///
///   flutter run --dart-define=NIVARAN_API_BASE=http://10.0.2.2:8000
///
/// (Use `http://10.0.2.2:8000` to reach a backend running on the host machine
/// from an Android emulator; `http://127.0.0.1:8000` from the iOS simulator.)
class AppConfig {
  const AppConfig._();

  /// Live hackathon API. CORS is open and no auth token is required for the
  /// citizen intake surface. Override with --dart-define as shown above.
  static const String apiBaseUrl = String.fromEnvironment(
    'NIVARAN_API_BASE',
    defaultValue: 'http://43.205.217.182:8000',
  );

  /// This client always identifies itself as the mobile APP channel.
  static const String channel = 'APP';

  /// We only ever send recognized transcript text (device STT), never audio.
  static const String transcriptSource = 'client_stt';

  /// Network timeout for every request.
  static const Duration requestTimeout = Duration(seconds: 30);

  /// Supported UI / speech languages.
  static const List<LanguageOption> languages = [
    LanguageOption(code: 'en', label: 'English', speechLocale: 'en_IN'),
    LanguageOption(code: 'hi', label: 'हिंदी', speechLocale: 'hi_IN'),
    LanguageOption(code: 'mr', label: 'मराठी', speechLocale: 'mr_IN'),
  ];
}

/// A language the user can switch between. [code] is sent to the API as
/// `language_code`; [speechLocale] configures the on-device recognizer.
class LanguageOption {
  const LanguageOption({
    required this.code,
    required this.label,
    required this.speechLocale,
  });

  final String code;
  final String label;
  final String speechLocale;
}
