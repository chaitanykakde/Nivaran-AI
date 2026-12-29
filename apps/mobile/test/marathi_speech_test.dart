import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';

import 'fakes.dart';

const _first = 'ही समस्या कोणत्या तालुक्यात आहे?';
const _second = 'घटनास्थळी असाल तर स्थान शेअर करा.';

void main() {
  FakeApi apiFor(String message, String language) => FakeApi(
        startHandler: (_) => session(
          status: 'NEEDS_INFO',
          message: message,
          detectedLanguage: language,
        ),
      );

  IntakeController controllerWith(FakeApi api, FakeTts tts, String language) =>
      IntakeController(
        api: api,
        speech: FakeSpeech(),
        receipts: memoryStore(),
        tts: tts,
      )..setLanguage(language);

  for (final (language, reply) in [
    ('mr', 'कृपया तुमचा तालुका सांगा.'),
    ('en', 'Which taluka is this in?'),
  ]) {
    test('a $language reply is spoken by Deepgram first', () async {
      final api = apiFor(reply, language);
      final tts = FakeTts();
      final controller = controllerWith(api, tts, language);

      await controller.sendText('पाणी गळत आहे');

      expect(api.synthesized, contains('$language|$reply'));
      expect(tts.spoken, [reply]);
      expect(tts.phoneCalls, 0);
      expect(controller.agentSpeaking, isFalse);
      expect(controller.voiceLoading, isFalse);
    });
  }

  test('a Hindi reply starts on the phone voice without a download', () async {
    final api = apiFor('कृपया तालुका बताएं। स्थान भी साझा करें।', 'hi')
      ..speechGap = const Duration(seconds: 5);
    final tts = FakeTts();
    final controller = controllerWith(api, tts, 'hi');

    await controller.sendText('पानी लीक हो रहा है');

    expect(api.synthesized, isEmpty);
    expect(tts.clipCalls, 0);
    expect(tts.spoken, ['कृपया तालुका बताएं। स्थान भी साझा करें।']);
    expect(tts.lastLanguage, 'hi');
    expect(controller.agentSpeaking, isFalse);
  });

  test('Hindi uses Deepgram when the phone has no woman voice', () async {
    final api = apiFor('कृपया तालुका बताएं।', 'hi');
    final tts = FakeTts()..phoneFails = true;
    final controller = controllerWith(api, tts, 'hi');

    await controller.sendText('पानी लीक हो रहा है');

    expect(tts.phoneCalls, 0);
    expect(tts.clipCalls, 1);
    expect(tts.spoken, ['कृपया तालुका बताएं.']);
  });

  test(
      'a Marathi grievance reply stays on Marathi when speech was tagged Hindi',
      () async {
    final api = apiFor('$_first $_second', 'mr');
    final tts = FakeTts();
    final controller = controllerWith(api, tts, 'mr');
    controller.detectedSpeechLang = 'hi';

    await controller.sendText('माझ्या घरासमोर कचरा पडला आहे');

    expect(tts.spoken, [_first, _second]);
    expect(api.synthesized, containsAll(['mr|$_first', 'mr|$_second']));
    expect(api.synthesized.where((line) => line.startsWith('hi|')), isEmpty);
  });

  test('the next sentence is requested before the first one ends', () async {
    final api = apiFor('$_first $_second', 'mr')
      ..streamChunks = ['$_first $_second'];
    final tts = FakeTts()..delay = const Duration(milliseconds: 80);
    final controller = controllerWith(api, tts, 'mr');

    final sending = controller.sendText('माझ्या घरासमोर कचरा पडला आहे');
    await Future<void>.delayed(const Duration(milliseconds: 30));

    expect(tts.prepared, contains('mr'));
    expect(tts.spoken, [_first]);
    expect(api.synthesized, contains('mr|$_second'));
    await sending;
    expect(tts.spoken, [_first, _second]);
    expect(api.synthesized.where((line) => line == 'mr|$_second').length, 1);
  });

  test('speech starts on the first streamed sentence', () async {
    final api = apiFor('$_first $_second', 'mr')
      ..streamChunks = ['$_first ', _second]
      ..streamGap = const Duration(milliseconds: 40);
    final tts = FakeTts()..delay = const Duration(milliseconds: 80);
    final controller = controllerWith(api, tts, 'mr');

    final sending = controller.sendText('माझ्या घरासमोर कचरा पडला आहे');
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(tts.spoken, [_first]);
    await sending;
    expect(tts.spoken, [_first, _second]);
    expect(tts.phoneCalls, 0);
  });

  test('the phone voice speaks the whole reply when Deepgram fails', () async {
    final api = apiFor('$_first $_second', 'mr')..speechFails = true;
    final tts = FakeTts();
    final controller = controllerWith(api, tts, 'mr');

    await controller.sendText('पाणी गळत आहे');

    expect(tts.clipCalls, 0);
    expect(tts.phoneCalls, 1);
    expect(tts.spoken, ['$_first $_second']);
    expect(tts.lastLanguage, 'mr');
  });

  test('ending the chat stops the sentences that are left', () async {
    final api = apiFor('$_first $_second', 'mr');
    final tts = FakeTts()..delay = const Duration(milliseconds: 60);
    final controller = controllerWith(api, tts, 'mr');

    final sending = controller.sendText('पाणी गळत आहे');
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(tts.spoken, [_first]);
    await controller.endVoiceSession();
    await sending;

    expect(tts.spoken, [_first]);
    expect(controller.agentSpeaking, isFalse);
  });

  test('the label says the voice is loading until the first clip is ready',
      () async {
    final api = apiFor(_first, 'mr')
      ..speechGap = const Duration(milliseconds: 60);
    final tts = FakeTts()..delay = const Duration(milliseconds: 60);
    final controller = controllerWith(api, tts, 'mr');

    final sending = controller.sendText('पाणी गळत आहे');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(controller.voiceLoading, isTrue);
    expect(controller.agentSpeaking, isTrue);
    await Future<void>.delayed(const Duration(milliseconds: 60));
    expect(controller.voiceLoading, isFalse);
    expect(controller.agentSpeaking, isTrue);
    await sending;
  });
}
