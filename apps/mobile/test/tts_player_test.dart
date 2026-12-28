import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/speech/tts_player.dart';

void main() {
  test('a finished device reply is not treated as a failed start', () {
    expect(deviceSpeechFinished(1), isTrue);
    expect(deviceSpeechFinished(true), isTrue);
    expect(deviceSpeechFinished(null), isTrue);
    expect(deviceSpeechFinished(0), isFalse);
    expect(deviceSpeechFinished(false), isFalse);
  });
}
