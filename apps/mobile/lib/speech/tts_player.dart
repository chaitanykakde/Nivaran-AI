import 'dart:async';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';

import 'speech_capture.dart';

/// Phone speech returns 1 when the reply starts. Flutter web waits until the
/// browser voice finishes and then returns null. Both mean the reply was spoken,
/// so the server audio fallback must not play the same line again.
bool deviceSpeechFinished(Object? result) =>
    result == null || result == 1 || result == true;

/// Map API or UI language values onto the three citizen voices.
String speechLocale(String language) {
  final code = language.trim().toLowerCase().replaceAll('_', '-');
  if (code == 'mr' || code.startsWith('mr-') || code.startsWith('marathi')) {
    return 'mr-IN';
  }
  if (code == 'hi' || code.startsWith('hi-') || code.startsWith('hindi')) {
    return 'hi-IN';
  }
  return 'en-IN';
}

/// Server speech accepts the short citizen language codes.
String speechLanguage(String language) {
  return switch (speechLocale(language)) {
    'mr-IN' => 'mr',
    'hi-IN' => 'hi',
    _ => 'en',
  };
}

/// iOS pauses hard on a Marathi danda and on line breaks. Keep the sentence,
/// and let the voice continue through the reply.
String speechText(String text) {
  return text
      .replaceAll('।', '. ')
      .replaceAll('\n', ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

final _sentenceBreak = RegExp(r'(?<=[.!?;])\s+');
final _sentenceEnd = RegExp(r'[।.!?;\n](?=\s|$)');

/// Splits a reply into sentences so the first one can play while the others are
/// still being made. A very short sentence is joined to the next one.
List<String> speechPieces(String text) {
  final pieces = <String>[];
  for (final part in speechText(text).split(_sentenceBreak)) {
    if (part.isEmpty) continue;
    if (pieces.isNotEmpty && pieces.last.length < 24) {
      pieces.last = '${pieces.last} $part';
    } else {
      pieces.add(part);
    }
  }
  return pieces;
}

/// The part of a streaming reply that ends on a finished sentence.
String finishedSpeech(String text) {
  final ends = _sentenceEnd.allMatches(text);
  return ends.isEmpty ? '' : text.substring(0, ends.last.end);
}

const _femaleNames = {
  'lekha',
  'veena',
  'kanya',
  'tara',
  'ananya',
  'samantha',
  'karen',
  'moira',
  'tessa',
  'fiona',
  'serena',
  'kate',
  'susan',
};

const _maleNames = {
  'rishi',
  'alex',
  'aman',
  'daniel',
  'fred',
  'aaron',
  'arthur',
  'gordon',
  'nathan',
  'oliver',
  'tom',
};

/// Pick one woman voice for Hindi, Marathi, or English. Male voices are skipped.
Map<String, String>? pickFemaleVoice(List<dynamic> voices, String locale) {
  final wanted = locale.toLowerCase();
  final language = wanted.split('-').first;
  Map<String, String>? best;
  var bestScore = -1;
  for (final item in voices) {
    if (item is! Map) continue;
    final voiceLocale =
        '${item['locale'] ?? ''}'.toLowerCase().replaceAll('_', '-');
    if (voiceLocale != wanted && !voiceLocale.startsWith('$language-')) {
      continue;
    }
    if (language == 'en' && voiceLocale != 'en-in' && wanted == 'en-in') {
      // Keep English on the Indian voice when that woman voice is installed.
      final hasIndianFemale = voices.any((other) {
        if (other is! Map) return false;
        final otherLocale =
            '${other['locale'] ?? ''}'.toLowerCase().replaceAll('_', '-');
        return otherLocale == 'en-in' && _isFemaleVoice(other);
      });
      if (hasIndianFemale) continue;
    }
    if (!_isFemaleVoice(item)) continue;
    final quality = '${item['quality'] ?? ''}'.toLowerCase();
    final gender = '${item['gender'] ?? ''}'.toLowerCase();
    var score = gender == 'female' ? 20 : 10;
    if (voiceLocale == wanted) score += 5;
    score += quality == 'premium'
        ? 3
        : quality == 'enhanced'
            ? 2
            : 1;
    if (score > bestScore) {
      bestScore = score;
      best = {
        'name': '${item['name'] ?? ''}',
        'locale': '${item['locale'] ?? locale}',
        if ('${item['identifier'] ?? ''}'.isNotEmpty)
          'identifier': '${item['identifier']}',
      };
    }
  }
  if (best == null || (best['name'] ?? '').isEmpty) return null;
  return best;
}

bool _isFemaleVoice(Map<dynamic, dynamic> voice) {
  final gender = '${voice['gender'] ?? ''}'.toLowerCase();
  final name = '${voice['name'] ?? ''}'.toLowerCase();
  if (gender == 'male' || _maleNames.contains(name)) return false;
  if (gender == 'female' || _femaleNames.contains(name)) return true;
  // A single unspecified voice is usable only when it is not marked male.
  return gender.isEmpty || gender == 'unspecified';
}

class AudioTtsPlayer implements TtsPlayer {
  AudioTtsPlayer() : _player = AudioPlayer();

  final AudioPlayer _player;
  final FlutterTts _local = FlutterTts();
  bool _iosReady = false;
  bool _playerReady = false;
  bool _clipPlayed = false;
  Completer<void>? _clipDone;
  bool _utteranceActive = false;
  bool _speechSettingsReady = false;
  String? _readyLocale;
  Future<void> _prepareChain = Future<void>.value();
  List<dynamic>? _voices;
  final Map<String, Map<String, String>> _femaleVoices = {};

  @override
  Future<void> prepare(String language) {
    final run = _prepareChain.then((_) => _prepareNow(language));
    _prepareChain = run.catchError((_) {});
    return run;
  }

  Future<void> _prepareNow(String language) async {
    // The microphone leaves iOS in a recording session. Switch back to playback
    // before the reply, otherwise the text is on screen while speech stays silent.
    _iosReady = false;
    await _prepareIosPlayback();
    final locale = speechLocale(language);
    final selected = await _selectFemaleVoice(locale);
    if (!selected) {
      _readyLocale = null;
      return;
    }
    if (!_speechSettingsReady) {
      await _local.setSpeechRate(0.5);
      await _local.awaitSpeakCompletion(true);
      _speechSettingsReady = true;
    }
    _readyLocale = locale;
  }

  @override
  Future<void> speakText(String text, String language) async {
    final spoken = speechText(text);
    if (spoken.isEmpty) return;
    final locale = speechLocale(language);
    if (_readyLocale != locale) {
      await prepare(language);
    }
    if (_readyLocale != locale) {
      throw StateError('No woman voice for $locale');
    }
    // An idle clip player should not be stopped. That stop can hold the first word.
    if (_clipPlayed) {
      _releaseClip();
      try {
        await _player.stop();
      } catch (_) {}
      _clipPlayed = false;
    }
    if (_utteranceActive) {
      await _local.stop();
      _utteranceActive = false;
    }
    _utteranceActive = true;
    try {
      final started = await _local.speak(spoken);
      if (!deviceSpeechFinished(started)) {
        throw StateError('Device speech did not start');
      }
    } finally {
      _utteranceActive = false;
    }
  }

  Future<void> _prepareIosPlayback() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.iOS || _iosReady) {
      return;
    }
    try {
      // Release the recording session left by the microphone, then play on the speaker.
      await _local.setSharedInstance(false);
      await _local.setIosAudioCategory(
        IosTextToSpeechAudioCategory.playback,
        const [],
        IosTextToSpeechAudioMode.defaultMode,
      );
      await _local.setSharedInstance(true);
      _iosReady = true;
    } catch (_) {
      // Speech can still play if the audio session cannot be changed.
    }
  }

  Future<bool> _selectFemaleVoice(String locale) async {
    final cached = _femaleVoices[locale];
    if (cached != null) {
      await _local.setVoice(cached);
      return true;
    }
    try {
      if (_voices == null || _voices!.isEmpty) {
        _voices = await _loadVoices();
      }
      final best = pickFemaleVoice(_voices ?? const [], locale);
      if (best != null) {
        await _local.setVoice(best);
        _femaleVoices[locale] = best;
        return true;
      }
    } catch (_) {}

    // Do not fall back to the system default voice. That default can be male.
    return false;
  }

  Future<List<dynamic>> _loadVoices() async {
    final raw = await _local.getVoices;
    return raw is List ? raw : const [];
  }

  @override
  Future<void> speak(Uint8List mpegBytes) async {
    if (_utteranceActive) await _local.stop();
    if (_clipDone != null) {
      _releaseClip();
      await _player.stop();
    }
    final done = Completer<void>();
    _clipDone = done;
    _clipPlayed = true;
    Object? failure;
    // Listen before playing so the end of a very short clip is not missed.
    final ended = _player.onPlayerComplete.listen(
      (_) {
        if (!done.isCompleted) done.complete();
      },
      onError: (Object error) {
        failure = error;
        if (!done.isCompleted) done.complete();
      },
    );
    try {
      await _prepareIosPlayback();
      await _preparePlayer();
      if (done.isCompleted) return;
      await _player.play(BytesSource(mpegBytes, mimeType: 'audio/mpeg'));
      // Speech was stopped while this clip was still loading.
      if (done.isCompleted && _clipDone == null) await _player.stop();
      await done.future;
      if (failure != null) throw StateError('Clip playback failed: $failure');
    } finally {
      await ended.cancel();
      if (identical(_clipDone, done)) _clipDone = null;
    }
  }

  /// A stopped clip never reports that it finished, so end its wait here.
  void _releaseClip() {
    final done = _clipDone;
    _clipDone = null;
    if (done != null && !done.isCompleted) done.complete();
  }

  Future<void> _preparePlayer() async {
    if (_playerReady) return;
    try {
      await _player.setReleaseMode(ReleaseMode.stop);
      await _player.setVolume(1);
      await _player.setAudioContext(
        AudioContext(
          iOS: AudioContextIOS(
            category: AVAudioSessionCategory.playback,
            options: const {AVAudioSessionOptions.mixWithOthers},
          ),
          android: const AudioContextAndroid(
            isSpeakerphoneOn: true,
            stayAwake: false,
            contentType: AndroidContentType.speech,
            usageType: AndroidUsageType.assistanceAccessibility,
            audioFocus: AndroidAudioFocus.gain,
          ),
        ),
      );
    } catch (_) {
      // Playback can still start if the audio session cannot be changed.
    }
    _playerReady = true;
  }

  @override
  Future<void> stop() async {
    _releaseClip();
    await _local.stop();
    await _player.stop();
  }

  @override
  Future<void> dispose() async {
    _releaseClip();
    await _local.stop();
    await _player.dispose();
  }
}
