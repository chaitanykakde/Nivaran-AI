import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'api/api_client.dart';
import 'screens/intake_shell.dart';
import 'speech/live_speech_service.dart';
import 'speech/tts_player.dart';
import 'state/intake_controller.dart';
import 'state/receipt_store.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const NivaranApp());
}

class NivaranApp extends StatelessWidget {
  const NivaranApp({super.key, this.controller, this.useGoogleFonts = true});

  /// Optional injected controller for widget tests.
  final IntakeController? controller;
  final bool useGoogleFonts;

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
        );
      },
      child: MaterialApp(
        title: 'Nanded Citizen Grievance Portal',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.light(useGoogleFonts: useGoogleFonts),
        home: const IntakeShell(),
      ),
    );
  }
}
