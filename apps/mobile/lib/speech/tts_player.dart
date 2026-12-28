import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter_tts/flutter_tts.dart';

import 'speech_capture.dart';

/// Phone speech returns 1 when the reply starts. Flutter web waits until the
/// browser voice finishes and then returns null. Both mean the reply was spoken,
/// so the server audio fallback must not play the same line again.
bool deviceSpeechFinished(Object? result) =>
    result == null || result == 1 || result == true;

class AudioTtsPlayer implements TtsPlayer {
  AudioTtsPlayer() : _player = AudioPlayer();

  final AudioPlayer _player;
  final FlutterTts _local = FlutterTts();

  @override
  Future<void> speakText(String text, String language) async {
    final spoken = text.trim();
    if (spoken.isEmpty) return;
    await _player.stop();
    await _local.stop();
    final locale = switch (language.toLowerCase()) {
      'hi' => 'hi-IN',
      'mr' => 'mr-IN',
      _ => 'en-IN',
    };
    final available = await _local.isLanguageAvailable(locale);
    if (available != true && available != 1) {
      throw StateError('No device voice for $locale');
    }
    await _local.setLanguage(locale);
    await _local.setSpeechRate(0.48);
    await _local.awaitSpeakCompletion(true);
    final started = await _local.speak(spoken);
    if (!deviceSpeechFinished(started)) {
      throw StateError('Device speech did not start');
    }
  }

  @override
  Future<void> speak(Uint8List mpegBytes) async {
    await _local.stop();
    await _player.stop();
    await _player.play(BytesSource(mpegBytes, mimeType: 'audio/mpeg'));
    await _player.onPlayerComplete.first;
  }

  @override
  Future<void> stop() async {
    await _local.stop();
    await _player.stop();
  }

  @override
  Future<void> dispose() async {
    await _local.stop();
    await _player.dispose();
  }
}
