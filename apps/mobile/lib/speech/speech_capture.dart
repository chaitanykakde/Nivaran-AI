import 'dart:typed_data';

class SpeechCaptureResult {
  const SpeechCaptureResult({
    required this.transcript,
    this.language = 'en',
    this.audioWav,
  });

  final String transcript;
  final String language;
  final Uint8List? audioWav;
}

enum SpeechCaptureError { denied, unavailable, empty, failed }

class SpeechCaptureException implements Exception {
  SpeechCaptureException(this.code, [this.message]);
  final SpeechCaptureError code;
  final String? message;
}

/// Mode 1 dictation and Mode 2 turn capture. Stopping never submits intake.
abstract class SpeechCapture {
  bool get isListening;
  Future<bool> ensureReady();
  Future<void> start({
    required void Function(String partial, String language) onPartial,
    required void Function(double level) onLevel,
    void Function()? onUtteranceEnd,
  });
  Future<SpeechCaptureResult> stop();
  Future<void> cancel();
  Future<void> dispose();
}

abstract class TtsPlayer {
  Future<void> speak(Uint8List mpegBytes);
  Future<void> stop();
  Future<void> dispose();
}
