import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'api/api_client.dart';
import 'screens/intake_shell.dart';
import 'screens/mobile_splash.dart';
import 'speech/live_speech_service.dart';
import 'speech/tts_player.dart';
import 'state/citizen_session_store.dart';
import 'state/intake_controller.dart';
import 'state/receipt_store.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const NivaranApp());
}

class NivaranApp extends StatelessWidget {
  const NivaranApp({
    super.key,
    this.controller,
    this.useGoogleFonts = true,
    this.showSplash,
  });

  /// Optional injected controller for widget tests.
  final IntakeController? controller;
  final bool useGoogleFonts;

  /// Phone builds show the opening animation. Website builds skip it.
  /// Tests pass false so they land on the complaint page immediately.
  final bool? showSplash;

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) {
        if (controller != null) return controller!;
        final api = ApiClient();
        return IntakeController(
          api: api,
          speech: LiveSpeechService(api),
          tts: AudioTtsPlayer(),
          receipts: PrefsReceiptStore(),
          sessions: PrefsCitizenSessionStore(),
        );
      },
      child: MaterialApp(
        title: 'Nanded Citizen Grievance Portal',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.light(useGoogleFonts: useGoogleFonts),
        home: MobileSplashGate(
          enabled: showSplash ?? !kIsWeb,
          child: const IntakeShell(),
        ),
      ),
    );
  }
}
