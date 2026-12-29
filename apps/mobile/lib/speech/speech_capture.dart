import 'dart:typed_data';

class SpeechCaptureResult {
  const SpeechCaptureResult({
    required this.transcript,
    this.language,
    this.audioWav,
  });

  final String transcript;

  /// Language actually heard, or null when it could not be told.
  final String? language;
  final Uint8List? audioWav;
}

enum SpeechCaptureError { denied, unavailable, empty, failed }

class SpeechCaptureException implements Exception {
  SpeechCaptureException(this.code, [this.message]);
  final SpeechCaptureError code;
  final String? message;
}

/// Dictation capture for the intake composer. It listens until [stop] is called,
/// pauses included. Stopping never submits intake.
abstract class SpeechCapture {
  bool get isListening;
  Future<bool> ensureReady();
  Future<void> start({
    required void Function(String partial, String? language) onPartial,
    required void Function(double level) onLevel,
    String? languageHint,
  });
  Future<SpeechCaptureResult> stop();
  Future<void> cancel();
  Future<void> dispose();
}

abstract class TtsPlayer {
  Future<void> prepare(String language);
  Future<void> speak(Uint8List mpegBytes);
  Future<void> speakText(String text, String language);
  Future<void> stop();
  Future<void> dispose();
}
