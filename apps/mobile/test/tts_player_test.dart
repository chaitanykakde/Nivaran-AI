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

  test('Marathi language tags use the Marathi voice', () {
    expect(speechLocale('mr'), 'mr-IN');
    expect(speechLocale('mr-IN'), 'mr-IN');
    expect(speechLocale('mr_IN'), 'mr-IN');
    expect(speechLanguage('mr-IN'), 'mr');
    expect(speechLocale('hi'), 'hi-IN');
    expect(speechLocale('en'), 'en-IN');
  });

  test('Marathi reply text is spoken as one continuous line', () {
    expect(
      speechText('समस्या कुठे आहे?\nतालुका आणि ठिकाण सांगा।'),
      'समस्या कुठे आहे? तालुका आणि ठिकाण सांगा.',
    );
  });

  test('a reply is split into sentences, with short ones joined', () {
    expect(
      speechPieces('ठीक आहे. ही समस्या कोणत्या तालुक्यात आहे? स्थान शेअर करा।'),
      ['ठीक आहे. ही समस्या कोणत्या तालुक्यात आहे?', 'स्थान शेअर करा.'],
    );
    expect(speechPieces('No ending'), ['No ending']);
    expect(speechPieces('  '), isEmpty);
  });

  test('a half-written sentence is not spoken yet', () {
    expect(finishedSpeech('Which taluka'), '');
    expect(finishedSpeech('Which taluka? Share the'), 'Which taluka?');
    expect(finishedSpeech('About 2.5 km away'), '');
  });

  test('speech stays on a woman voice for Hindi, Marathi, and English', () {
    final voices = [
      {
        'name': 'Rishi',
        'locale': 'hi-IN',
        'gender': 'male',
        'quality': 'enhanced'
      },
      {
        'name': 'Lekha',
        'locale': 'hi-IN',
        'gender': 'female',
        'quality': 'default'
      },
      {
        'name': 'Pratik',
        'locale': 'mr-IN',
        'gender': 'male',
        'quality': 'premium'
      },
      {
        'name': 'Ananya',
        'locale': 'mr-IN',
        'gender': 'female',
        'quality': 'default'
      },
      {
        'name': 'Daniel',
        'locale': 'en-GB',
        'gender': 'male',
        'quality': 'enhanced'
      },
      {
        'name': 'Veena',
        'locale': 'en-IN',
        'gender': 'female',
        'quality': 'default'
      },
    ];

    expect(pickFemaleVoice(voices, 'hi-IN')?['name'], 'Lekha');
    expect(pickFemaleVoice(voices, 'mr-IN')?['name'], 'Ananya');
    expect(
      pickFemaleVoice(
        [
          {'name': 'Aman', 'locale': 'mr-IN', 'quality': 'enhanced'},
          {'name': 'Tara', 'locale': 'mr-IN', 'quality': 'default'},
        ],
        'mr-IN',
      )?['name'],
      'Tara',
    );
    expect(pickFemaleVoice(voices, 'en-IN')?['name'], 'Veena');
    expect(
      pickFemaleVoice(
        [
          {'name': 'Rishi', 'locale': 'hi-IN', 'gender': 'male'},
        ],
        'hi-IN',
      ),
      isNull,
    );
  });

  test('unsupported languages use English', () {
    expect(speechLanguage('fr'), 'en');
    expect(speechLanguage('hinglish'), 'en');
  });
}
