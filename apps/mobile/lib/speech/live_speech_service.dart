import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:record/record.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;
import 'package:web_socket_channel/web_socket_channel.dart';

import '../api/api_client.dart';
import 'speech_capture.dart';
import 'wav.dart';

/// Records microphone PCM, streams it to live Deepgram when available, and
/// otherwise posts a WAV clip to `/api/speech/stt`. Stopping never files intake.
class LiveSpeechService implements SpeechCapture {
  LiveSpeechService(this._api);

  final NivaranApi _api;
  final AudioRecorder _recorder = AudioRecorder();
  final stt.SpeechToText _fallback = stt.SpeechToText();

  WebSocketChannel? _socket;
  StreamSubscription<Uint8List>? _pcmSub;
  StreamSubscription<dynamic>? _wsSub;
  final BytesBuilder _pcm = BytesBuilder(copy: false);
  Completer<SpeechCaptureResult>? _liveDone;
  String _finals = '';
  String _language = 'en';
  bool _listening = false;
  bool _live = false;
  void Function(String partial, String language)? _onPartial;
  void Function(double level)? _onLevel;
  void Function()? _onUtteranceEnd;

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
    required void Function(String partial, String language) onPartial,
    required void Function(double level) onLevel,
    void Function()? onUtteranceEnd,
  }) async {
    if (_listening) return;
    final allowed = await ensureReady();
    if (!allowed) {
      throw SpeechCaptureException(SpeechCaptureError.denied);
    }
    _onPartial = onPartial;
    _onLevel = onLevel;
    _onUtteranceEnd = onUtteranceEnd;
    _pcm.clear();
    _finals = '';
    _language = 'en';
    _liveDone = Completer<SpeechCaptureResult>();

    final liveOk = await _tryStartLive();
    _live = liveOk;
    try {
      final stream = await _recorder.startStream(
        const RecordConfig(
          encoder: AudioEncoder.pcm16bits,
          sampleRate: 16000,
          numChannels: 1,
        ),
      );
      _pcmSub = stream.listen((chunk) {
        _pcm.add(chunk);
        _onLevel?.call(pcm16Rms(chunk) * 4);
        if (_live && _socket != null) {
          _socket!.sink.add(chunk);
        }
      });
      _listening = true;
    } catch (_) {
      await _startFallbackListen();
    }
  }

  Future<bool> _tryStartLive() async {
    try {
      final channel = WebSocketChannel.connect(_api.liveSpeechUri());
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
          if (type == 'error') {
            if (!ready.isCompleted) ready.complete(false);
            return;
          }
          if (type == 'utterance_end') {
            _onUtteranceEnd?.call();
            return;
          }
          if (type != 'transcript') return;
          final piece = (msg['transcript'] as String? ?? '').trim();
          _language = (msg['language'] as String? ?? _language);
          if (msg['is_final'] == true) {
            if (piece.isNotEmpty) {
              _finals = '$_finals $piece'.trim();
            }
            _onPartial?.call(_finals, _language);
            if (msg['speech_final'] == true) {
              _onUtteranceEnd?.call();
            }
          } else {
            _onPartial?.call('$_finals $piece'.trim(), _language);
          }
        },
        onError: (_) {
          if (!ready.isCompleted) ready.complete(false);
        },
        onDone: () {
          if (!ready.isCompleted) ready.complete(false);
          _finishLiveIfNeeded();
        },
      );
      return await ready.future.timeout(
        const Duration(milliseconds: 2500),
        onTimeout: () => false,
      );
    } catch (_) {
      await _closeSocket();
      return false;
    }
  }

  Future<void> _startFallbackListen() async {
    try {
      final ok = await _fallback.initialize();
      if (!ok) {
        throw SpeechCaptureException(SpeechCaptureError.unavailable);
      }
      _listening = true;
      await _fallback.listen(
        onResult: (result) {
          _finals = result.recognizedWords;
          _onPartial?.call(_finals, _language);
          if (result.finalResult) _onUtteranceEnd?.call();
        },
        listenOptions: stt.SpeechListenOptions(
          partialResults: true,
          listenMode: stt.ListenMode.dictation,
        ),
      );
    } catch (e) {
      if (e is SpeechCaptureException) rethrow;
      throw SpeechCaptureException(SpeechCaptureError.failed, e.toString());
    }
  }

  @override
  Future<SpeechCaptureResult> stop() async {
    if (!_listening && _pcm.isEmpty && _finals.isEmpty) {
      return const SpeechCaptureResult(transcript: '');
    }
    _listening = false;
    try {
      await _recorder.stop();
    } catch (_) {}
    await _pcmSub?.cancel();
    _pcmSub = null;
    try {
      await _fallback.stop();
    } catch (_) {}

    if (_live && _socket != null) {
      try {
        _socket!.sink.add(jsonEncode({'type': 'CloseStream'}));
      } catch (_) {}
      try {
        final live = await _liveDone!.future.timeout(const Duration(milliseconds: 900));
        await _closeSocket();
        if (live.transcript.trim().isNotEmpty) return live;
      } catch (_) {
        await _closeSocket();
      }
    } else {
      await _closeSocket();
    }

    final pcm = _pcm.takeBytes();
    if (pcm.isNotEmpty) {
      try {
        final wav = wrapPcm16Wav(Uint8List.fromList(pcm));
        final sttResult = await _api.transcribe(wav);
        if (sttResult.transcript.isNotEmpty) {
          return SpeechCaptureResult(
            transcript: sttResult.transcript,
            language: sttResult.language,
            audioWav: wav,
          );
        }
      } catch (_) {
        // Fall through to on-device / live partials.
      }
    }
    final text = _finals.trim();
    if (text.isEmpty) {
      throw SpeechCaptureException(SpeechCaptureError.empty);
    }
    return SpeechCaptureResult(transcript: text, language: _language);
  }

  void _finishLiveIfNeeded() {
    if (_liveDone == null || _liveDone!.isCompleted) return;
    _liveDone!.complete(
      SpeechCaptureResult(transcript: _finals.trim(), language: _language),
    );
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
    _listening = false;
    _finals = '';
    _pcm.clear();
    try {
      await _recorder.stop();
    } catch (_) {}
    await _pcmSub?.cancel();
    _pcmSub = null;
    try {
      await _fallback.cancel();
    } catch (_) {}
    await _closeSocket();
    _finishLiveIfNeeded();
  }

  @override
  Future<void> dispose() async {
    await cancel();
    await _recorder.dispose();
  }
}
