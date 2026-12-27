import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:record/record.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../api/api_client.dart';
import 'speech_capture.dart';
import 'wav.dart';

/// Records microphone PCM, streams it to live Deepgram when available, and
/// otherwise posts a WAV clip to `/api/speech/stt`.
///
/// Recording continues through pauses until [stop] is called, and stopping never
/// files intake. Audio is held in memory only.
class LiveSpeechService implements SpeechCapture {
  LiveSpeechService(this._api);

  final NivaranApi _api;
  final AudioRecorder _recorder = AudioRecorder();

  WebSocketChannel? _socket;
  StreamSubscription<Uint8List>? _pcmSub;
  StreamSubscription<dynamic>? _wsSub;
  final List<Uint8List> _chunks = [];
  Completer<void>? _liveDone;
  Future<void>? _connecting;
  String _finals = '';
  String _interim = '';
  /// Characters heard per language; the most spoken one wins.
  final Map<String, int> _heard = {};
  int _sent = 0;
  bool _liveLost = false;
  String? _languageHint;
  bool _listening = false;
  int _attempt = 0;
  bool _live = false;
  void Function(String partial, String? language)? _onPartial;
  void Function(double level)? _onLevel;

  String? get _language => _heard.isEmpty
      ? null
      : _heard.entries.reduce((a, b) => b.value > a.value ? b : a).key;

  @override
  bool get isListening => _listening;

  @override
  Future<bool> ensureReady() async {
    try {
      return await _recorder.hasPermission();
    } catch (_) {
      return false;
    }
  }

  @override
  Future<void> start({
    required void Function(String partial, String? language) onPartial,
    required void Function(double level) onLevel,
    String? languageHint,
  }) async {
    if (_listening) return;
    final attempt = ++_attempt;
    final allowed = await ensureReady();
    if (!allowed) {
      throw SpeechCaptureException(SpeechCaptureError.denied);
    }
    _onPartial = onPartial;
    _onLevel = onLevel;
    _chunks.clear();
    _finals = '';
    _interim = '';
    _heard.clear();
    _sent = 0;
    _live = false;
    _liveLost = false;
    _languageHint = languageHint;
    _liveDone = Completer<void>();

    // Record first and connect alongside: words spoken while the live link is
    // still opening are kept and sent as soon as it is ready.
    try {
      final stream = await _recorder.startStream(
        const RecordConfig(
          encoder: AudioEncoder.pcm16bits,
          sampleRate: 16000,
          numChannels: 1,
        ),
      );
      if (attempt != _attempt) {
        // Cancelled while the microphone was opening: release it.
        await _recorder.stop();
        return;
      }
      _pcmSub = stream.listen((chunk) {
        _chunks.add(chunk);
        _onLevel?.call(pcm16VoiceLevel(chunk));
        _flush();
      });
      _listening = true;
    } catch (e) {
      // Say so rather than show "Listening" while nothing is being recorded.
      throw SpeechCaptureException(SpeechCaptureError.failed, e.toString());
    }
    _connecting = _tryStartLive().then((ok) {
      _live = ok;
      _liveLost = !ok;
      _flush();
    });
  }

  void _flush() {
    if (!_live || _liveLost || _socket == null) return;
    while (_sent < _chunks.length) {
      _socket!.sink.add(_chunks[_sent++]);
    }
  }

  Future<bool> _tryStartLive() async {
    try {
      final channel = WebSocketChannel.connect(_api.liveSpeechUri(languageHint: _languageHint));
      _socket = channel;
      final ready = Completer<bool>();
      _wsSub = channel.stream.listen(
        (event) {
          if (event is! String) return;
          Map<String, dynamic> msg;
          try {
            msg = jsonDecode(event) as Map<String, dynamic>;
          } catch (_) {
            return;
          }
          final type = msg['type'] as String?;
          if (type == 'ready' && !ready.isCompleted) {
            ready.complete(true);
            return;
          }
          if (type == 'complete') {
            _finishLiveIfNeeded();
            return;
          }
          if (type == 'error') {
            _liveLost = true;
            if (!ready.isCompleted) ready.complete(false);
            return;
          }
          if (type != 'transcript') return;
          final piece = (msg['transcript'] as String? ?? '').trim();
          if (msg['is_final'] == true) {
            _interim = '';
            if (piece.isNotEmpty) {
              _finals = '$_finals $piece'.trim();
              final lang = msg['language'] as String?;
              if (lang != null) {
                _heard[lang] = (_heard[lang] ?? 0) + piece.length;
              }
            }
          } else {
            _interim = piece;
          }
          _onPartial?.call('$_finals $_interim'.trim(), _language);
        },
        onError: (_) {
          _liveLost = true;
          if (!ready.isCompleted) ready.complete(false);
        },
        onDone: () {
          // Closed while still recording: the full clip is transcribed on stop.
          if (_listening) _liveLost = true;
          if (!ready.isCompleted) ready.complete(false);
          _finishLiveIfNeeded();
        },
      );
      return await ready.future.timeout(
        const Duration(seconds: 6),
        onTimeout: () => false,
      );
    } catch (_) {
      await _closeSocket();
      return false;
    }
  }

  @override
  Future<SpeechCaptureResult> stop() async {
    if (!_listening && _chunks.isEmpty && _finals.isEmpty) {
      return const SpeechCaptureResult(transcript: '');
    }
    _listening = false;
    try {
      await _recorder.stop();
    } catch (_) {}
    await _pcmSub?.cancel();
    _pcmSub = null;

    await _connecting;
    _connecting = null;
    final alreadyHeard = '$_finals $_interim'.trim();
    if (_live && !_liveLost && _socket != null) {
      _flush();
      try {
        _socket!.sink.add(jsonEncode({'type': 'CloseStream'}));
        // Words already on screen should not wait for the whole live link to drain.
        await _liveDone!.future.timeout(
          alreadyHeard.isEmpty
              ? const Duration(seconds: 3)
              : const Duration(milliseconds: 900),
        );
      } catch (_) {
        _liveLost = alreadyHeard.isEmpty;
      }
    }
    final liveText = '$_finals $_interim'.trim();
    await _closeSocket();
    if (liveText.isNotEmpty) {
      return SpeechCaptureResult(transcript: liveText, language: _language);
    }

    final builder = BytesBuilder(copy: false);
    _chunks.forEach(builder.add);
    _chunks.clear();
    final pcm = builder.takeBytes();
    if (pcm.isNotEmpty) {
      try {
        final wav = wrapPcm16Wav(Uint8List.fromList(pcm));
        final sttResult = await _api.transcribe(wav, languageHint: _languageHint);
        if (sttResult.transcript.isNotEmpty) {
          return SpeechCaptureResult(
            transcript: sttResult.transcript,
            language: sttResult.language,
            audioWav: wav,
          );
        }
      } catch (_) {
        // Fall through to whatever the live link already heard.
      }
    }
    final text = '$_finals $_interim'.trim();
    if (text.isEmpty) {
      throw SpeechCaptureException(SpeechCaptureError.empty);
    }
    return SpeechCaptureResult(transcript: text, language: _language);
  }

  void _finishLiveIfNeeded() {
    if (_liveDone == null || _liveDone!.isCompleted) return;
    _liveDone!.complete();
  }

  Future<void> _closeSocket() async {
    await _wsSub?.cancel();
    _wsSub = null;
    try {
      await _socket?.sink.close();
    } catch (_) {}
    _socket = null;
    _live = false;
  }

  @override
  Future<void> cancel() async {
    _attempt++;
    _listening = false;
    _onPartial = null;
    _onLevel = null;
    _finals = '';
    _interim = '';
    _chunks.clear();
    try {
      await _recorder.stop();
    } catch (_) {}
    await _pcmSub?.cancel();
    _pcmSub = null;
    await _closeSocket();
    _finishLiveIfNeeded();
  }

  @override
  Future<void> dispose() async {
    await cancel();
    await _recorder.dispose();
  }
}
