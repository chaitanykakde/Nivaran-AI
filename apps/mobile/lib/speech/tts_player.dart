import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';

import 'speech_capture.dart';

class AudioTtsPlayer implements TtsPlayer {
  AudioTtsPlayer() : _player = AudioPlayer();

  final AudioPlayer _player;

  @override
  Future<void> speak(Uint8List mpegBytes) async {
    await _player.stop();
    await _player.play(BytesSource(mpegBytes, mimeType: 'audio/mpeg'));
    await _player.onPlayerComplete.first;
  }

  @override
  Future<void> stop() => _player.stop();

  @override
  Future<void> dispose() => _player.dispose();
}
