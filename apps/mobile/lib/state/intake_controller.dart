import 'dart:async';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../config.dart';
import '../i18n.dart';
import '../speech/speech_capture.dart';
import 'receipt_store.dart';

enum LivePhase { idle, listening, thinking, speaking }

/// Session controller for Mode 1 chat and Mode 2 live voice.
///
/// Mode 1 dictation fills the composer and never auto-sends. Mode 2 may send
/// after a completed spoken turn. Switching modes keeps draft_id and history.
class IntakeController extends ChangeNotifier {
  IntakeController({
    required NivaranApi api,
    required SpeechCapture speech,
    required ReceiptStore receipts,
    TtsPlayer? tts,
    this.languageCode = 'en',
  })  : _api = api,
        _speech = speech,
        _receipts = receipts,
        _tts = tts;

  final NivaranApi _api;
  final SpeechCapture _speech;
  final ReceiptStore _receipts;
  final TtsPlayer? _tts;

  String languageCode;
  String composerText = '';
  String? micBanner;
  String? errorBanner;
  bool retryable = false;
  bool busy = false;
  bool dictating = false;
  bool dictationReview = false;
  bool liveMode = false;
  bool liveMuted = false;
  bool captionsOn = true;
  bool sidebarCollapsed = false;
  bool privacyRequested = false;
  LivePhase livePhase = LivePhase.idle;
  double audioLevel = 0;
  Duration dictationElapsed = Duration.zero;
  String detectedSpeechLang = 'en';

  String? draftId;
  String? streamToken;
  DraftSessionResponse? session;
  ConfirmCommitResponse? submitted;
  final List<ChatTurn> turns = [];
  List<SavedReceipt> recentReceipts = [];
  Map<String, String> departments = Map<String, String>.from(AppConfig.departmentNames);

  GrievanceStatus? trackResult;
  String? trackError;
  bool trackBusy = false;

  Timer? _dictationTimer;
  Timer? _vadTimer;
  DateTime? _lastVoiceAt;
  bool _heardVoice = false;
  String? _pendingRetryText;
  bool _liveLooping = false;

  String t(String key) => Strings.of(languageCode, key);

  bool get canSend => composerText.trim().isNotEmpty && !busy;
  bool get showWelcome => turns.isEmpty && submitted == null && !dictating;
  bool get showConfirmCard => session?.showConfirmCard == true && submitted == null;
  bool get showPrivacyShield => session?.showPrivacyShield == true;

  Future<void> bootstrap() async {
    recentReceipts = await _receipts.load();
    try {
      final live = await _api.getDepartments();
      if (live.isNotEmpty) departments = live;
    } catch (_) {}
    notifyListeners();
  }

  void setLanguage(String code) {
    languageCode = code;
    notifyListeners();
  }

  void setComposer(String value) {
    composerText = value;
    notifyListeners();
  }

  void toggleSidebar() {
    sidebarCollapsed = !sidebarCollapsed;
    notifyListeners();
  }

  void prefillPrompt(String text, {bool privacy = false}) {
    privacyRequested = privacy;
    composerText = text;
    notifyListeners();
  }

  Future<void> startDictation() async {
    if (busy || dictating || liveMode) return;
    micBanner = null;
    errorBanner = null;
    dictationReview = false;
    dictating = true;
    dictationElapsed = Duration.zero;
    notifyListeners();
    _dictationTimer?.cancel();
    _dictationTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      dictationElapsed += const Duration(seconds: 1);
      notifyListeners();
    });
    try {
      await _speech.start(
        onPartial: (partial, language) {
          composerText = partial;
          detectedSpeechLang = language;
          notifyListeners();
        },
        onLevel: (level) {
          audioLevel = level.clamp(0, 1);
          notifyListeners();
        },
        onUtteranceEnd: () {
          // Mode 1 silence timeout stops capture only. Never auto-send.
          unawaited(stopDictation());
        },
      );
    } on SpeechCaptureException catch (e) {
      dictating = false;
      _dictationTimer?.cancel();
      micBanner = e.code == SpeechCaptureError.denied ? t('micDenied') : t('speechFailed');
      notifyListeners();
    } catch (_) {
      dictating = false;
      _dictationTimer?.cancel();
      micBanner = t('speechFailed');
      notifyListeners();
    }
  }

  /// Stops Mode 1 capture and keeps the transcript editable. Does not send.
  Future<void> stopDictation() async {
    if (!dictating) return;
    dictating = false;
    _dictationTimer?.cancel();
    notifyListeners();
    try {
      final result = await _speech.stop();
      if (result.transcript.trim().isNotEmpty) {
        composerText = result.transcript.trim();
        detectedSpeechLang = result.language;
      }
      dictationReview = composerText.trim().isNotEmpty;
    } on SpeechCaptureException catch (e) {
      if (composerText.trim().isEmpty) {
        micBanner = e.code == SpeechCaptureError.denied ? t('micDenied') : t('speechFailed');
      } else {
        dictationReview = true;
      }
    } catch (_) {
      if (composerText.trim().isNotEmpty) {
        dictationReview = true;
      } else {
        micBanner = t('speechFailed');
      }
    }
    notifyListeners();
  }

  Future<void> cancelDictation() async {
    dictating = false;
    dictationReview = false;
    _dictationTimer?.cancel();
    await _speech.cancel();
    notifyListeners();
  }

  Future<void> sendComposer() async {
    if (dictating) {
      await stopDictation();
    }
    final text = composerText.trim();
    if (text.isEmpty || busy) return;
    composerText = '';
    dictationReview = false;
    await sendText(text);
  }

  Future<void> sendText(String text, {bool fromLive = false}) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || busy) return;
    busy = true;
    errorBanner = null;
    micBanner = null;
    retryable = false;
    _pendingRetryText = trimmed;
    turns.add(ChatTurn(text: trimmed, fromUser: true));
    turns.add(ChatTurn(text: '', fromUser: false, pending: true));
    if (fromLive) livePhase = LivePhase.thinking;
    notifyListeners();

    try {
      final DraftSessionResponse resp;
      if (draftId == null || streamToken == null) {
        resp = await _api.startSession(
          text: trimmed,
          languageCode: languageCode,
          privacyRequested: privacyRequested,
        );
        draftId = resp.draftId;
        streamToken = resp.streamToken ?? streamToken;
      } else {
        resp = await _api.reply(
          draftId: draftId!,
          streamToken: streamToken!,
          text: trimmed,
        );
      }
      _applySession(resp);
      _pendingRetryText = null;
      if (fromLive) {
        await _speakAgent(resp.agentText, resp.detectedLanguage ?? languageCode);
      }
    } on ApiException catch (e) {
      _failTurn(e.isRateLimited ? t('rateLimited') : e.message, retry: true);
    } catch (_) {
      _failTurn(t('networkError'), retry: true);
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> retryLast() async {
    final text = _pendingRetryText;
    if (text == null || busy) return;
    if (turns.isNotEmpty && turns.last.pending) {
      turns.removeLast();
    }
    if (turns.isNotEmpty && turns.last.fromUser && turns.last.text == text) {
      turns.removeLast();
    }
    composerText = text;
    await sendText(text, fromLive: liveMode);
  }

  void editDetails() {
    notifyListeners();
  }

  Future<void> confirmDraft() async {
    if (busy || draftId == null || streamToken == null || submitted != null) return;
    busy = true;
    notifyListeners();
    try {
      final result = await _api.confirm(draftId: draftId!, streamToken: streamToken!);
      submitted = result;
      await _receipts.upsert(
        SavedReceipt(
          grievanceId: result.grievanceId,
          receiptToken: result.receiptToken,
          categoryLabel: session?.draftCard.categoryLabel,
          status: result.status,
          privacyMode: result.privacyMode ?? session?.effectivePrivacy,
          anonRelayToken: session?.draftCard.anonRelayToken,
        ),
      );
      recentReceipts = await _receipts.load();
    } on ApiException catch (e) {
      errorBanner = e.message;
      retryable = true;
    } catch (_) {
      errorBanner = t('networkError');
      retryable = true;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> startLive() async {
    liveMode = true;
    liveMuted = false;
    livePhase = LivePhase.listening;
    notifyListeners();
    await _listenLiveTurn();
  }

  Future<void> toggleMute() async {
    liveMuted = !liveMuted;
    if (liveMuted) {
      await _speech.cancel();
      livePhase = LivePhase.idle;
    } else if (liveMode && !busy) {
      livePhase = LivePhase.listening;
      notifyListeners();
      await _listenLiveTurn();
      return;
    }
    notifyListeners();
  }

  Future<void> bargeIn() async {
    await _tts?.stop();
    if (liveMode && !liveMuted) {
      livePhase = LivePhase.listening;
      notifyListeners();
      await _listenLiveTurn();
    }
  }

  Future<void> switchToChat() async {
    await _stopLiveAudio();
    liveMode = false;
    livePhase = LivePhase.idle;
    notifyListeners();
  }

  Future<void> endLive() async {
    await _stopLiveAudio();
    liveMode = false;
    livePhase = LivePhase.idle;
    notifyListeners();
  }

  void toggleCaptions() {
    captionsOn = !captionsOn;
    notifyListeners();
  }

  Future<void> lookup(String rawId) async {
    trackBusy = true;
    trackError = null;
    trackResult = null;
    notifyListeners();
    if (rawId.trim().isEmpty) {
      trackBusy = false;
      trackError = t('emptyTrack');
      notifyListeners();
      return;
    }
    try {
      trackResult = await _api.getGrievance(rawId);
    } on ApiException catch (e) {
      trackError = e.message;
    } catch (_) {
      trackError = t('networkError');
    } finally {
      trackBusy = false;
      notifyListeners();
    }
  }

  Future<void> sendTrackFeedback(String decision) async {
    final status = trackResult;
    if (status == null) return;
    SavedReceipt? saved;
    for (final item in recentReceipts) {
      if (item.grievanceId == status.grievanceId) {
        saved = item;
        break;
      }
    }
    final token = saved?.receiptToken ?? submitted?.receiptToken;
    if (token == null || token.isEmpty) {
      trackError = 'Receipt token is required to confirm or dispute.';
      notifyListeners();
      return;
    }
    trackBusy = true;
    notifyListeners();
    try {
      await _api.sendFeedback(
        grievanceId: status.grievanceId,
        decision: decision,
        receiptToken: token,
      );
      trackResult = await _api.getGrievance(status.grievanceId);
    } on ApiException catch (e) {
      trackError = e.isConflict
          ? 'This grievance is not ready for confirm or dispute yet.'
          : e.message;
    } catch (_) {
      trackError = t('networkError');
    } finally {
      trackBusy = false;
      notifyListeners();
    }
  }

  Future<void> resetSession() async {
    await _stopLiveAudio();
    draftId = null;
    streamToken = null;
    session = null;
    submitted = null;
    turns.clear();
    composerText = '';
    privacyRequested = false;
    dictating = false;
    dictationReview = false;
    liveMode = false;
    errorBanner = null;
    micBanner = null;
    notifyListeners();
  }

  void _applySession(DraftSessionResponse resp) {
    session = resp;
    turns.removeWhere((t) => t.pending);
    final text = resp.agentText;
    if (text.isNotEmpty) {
      turns.add(ChatTurn(
        text: text,
        fromUser: false,
        languageBadge: resp.languageBadge,
      ));
    }
  }

  void _failTurn(String message, {required bool retry}) {
    turns.removeWhere((t) => t.pending);
    errorBanner = message;
    retryable = retry;
    if (_pendingRetryText != null) {
      composerText = _pendingRetryText!;
    }
    if (liveMode) livePhase = LivePhase.listening;
  }

  Future<void> _listenLiveTurn() async {
    if (!liveMode || liveMuted || _liveLooping) return;
    _liveLooping = true;
    livePhase = LivePhase.listening;
    _heardVoice = false;
    _lastVoiceAt = DateTime.now();
    notifyListeners();
    try {
      await _speech.start(
        onPartial: (partial, language) {
          composerText = partial;
          detectedSpeechLang = language;
          notifyListeners();
        },
        onLevel: (level) {
          audioLevel = level.clamp(0, 1);
          if (level > 0.08) {
            _heardVoice = true;
            _lastVoiceAt = DateTime.now();
          }
          notifyListeners();
        },
        onUtteranceEnd: () {
          unawaited(_finishLiveTurn());
        },
      );
      _vadTimer?.cancel();
      _vadTimer = Timer.periodic(const Duration(milliseconds: 250), (_) {
        if (!liveMode || liveMuted || livePhase != LivePhase.listening) return;
        final last = _lastVoiceAt;
        if (_heardVoice &&
            last != null &&
            DateTime.now().difference(last) > const Duration(milliseconds: 1400)) {
          unawaited(_finishLiveTurn());
        }
      });
    } on SpeechCaptureException catch (e) {
      micBanner = e.code == SpeechCaptureError.denied ? t('micDenied') : t('speechFailed');
      livePhase = LivePhase.idle;
      notifyListeners();
    } finally {
      _liveLooping = false;
    }
  }

  Future<void> _finishLiveTurn() async {
    if (!liveMode || livePhase != LivePhase.listening) return;
    _vadTimer?.cancel();
    livePhase = LivePhase.thinking;
    notifyListeners();
    String transcript = composerText.trim();
    try {
      final result = await _speech.stop();
      if (result.transcript.trim().isNotEmpty) {
        transcript = result.transcript.trim();
        detectedSpeechLang = result.language;
      }
    } catch (_) {}
    composerText = '';
    if (transcript.isEmpty) {
      if (liveMode && !liveMuted) await _listenLiveTurn();
      return;
    }
    if (_isVoiceConfirm(transcript) && showConfirmCard) {
      turns.add(ChatTurn(text: transcript, fromUser: true));
      await confirmDraft();
      if (submitted != null) {
        await _speakAgent(
          '${t('submitted')} ${submitted!.displayId}',
          languageCode,
        );
      }
      return;
    }
    await sendText(transcript, fromLive: true);
    if (liveMode && !liveMuted && submitted == null) {
      await _listenLiveTurn();
    }
  }

  Future<void> _speakAgent(String text, String language) async {
    if (!liveMode || text.trim().isEmpty || _tts == null) return;
    livePhase = LivePhase.speaking;
    notifyListeners();
    try {
      final bytes = await _api.synthesize(text, language);
      await _tts.speak(bytes);
    } catch (_) {
      // Keep the loop going even if TTS fails.
    }
  }

  bool _isVoiceConfirm(String text) {
    final lower = text.toLowerCase();
    return lower.contains('confirm') ||
        lower.contains('submit') ||
        lower.contains('हाँ जमा') ||
        lower.contains('पुष्टि') ||
        lower.contains('खात्री') ||
        lower.contains('होय सादर');
  }

  Future<void> _stopLiveAudio() async {
    _vadTimer?.cancel();
    _liveLooping = false;
    await _speech.cancel();
    await _tts?.stop();
  }

  @override
  void dispose() {
    _dictationTimer?.cancel();
    _vadTimer?.cancel();
    unawaited(_speech.dispose());
    unawaited(_tts?.dispose() ?? Future<void>.value());
    _api.close();
    super.dispose();
  }
}
