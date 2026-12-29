import 'dart:async';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../config.dart';
import '../i18n.dart';
import '../location/location_capture.dart';
import '../media/image_capture.dart';
import '../speech/speech_capture.dart';
import '../speech/tts_player.dart';
import 'citizen_session_store.dart';
import 'receipt_store.dart';

const int _maxPhotoBytes = 5 * 1024 * 1024;
const int _maxPhotos = 3;

/// Languages that start on the phone's own woman voice, with no download wait.
/// The other languages start on the Deepgram voice.
const Set<String> _phoneVoiceFirst = {'hi'};

/// How long a sentence waits for Deepgram before the phone voice takes over.
const Duration _clipWait = Duration(seconds: 8);

/// Sentences requested together, so the next is ready when one ends.
const int _clipsAhead = 3;
const int _maxSavedClips = 24;

/// Session controller for citizen intake chat.
///
/// The mic starts a voice chat. A pause after speech sends the turn, the
/// agent reply is spoken, and listening starts again until the mic is tapped.
class IntakeController extends ChangeNotifier {
  IntakeController({
    required NivaranApi api,
    required SpeechCapture speech,
    required ReceiptStore receipts,
    LocationCapture? locationCapture,
    ImageCapture? imageCapture,
    TtsPlayer? tts,
    CitizenSessionStore? sessions,
    this.languageCode = 'hi',
  })  : _api = api,
        _speech = speech,
        _tts = tts,
        _receipts = receipts,
        _sessions = sessions ?? MemoryCitizenSessionStore(),
        _location = locationCapture ?? const GeolocatorLocationCapture(),
        _images = imageCapture ?? ImagePickerCapture();

  final NivaranApi _api;
  final SpeechCapture _speech;
  final TtsPlayer? _tts;
  final ReceiptStore _receipts;
  final CitizenSessionStore _sessions;
  final LocationCapture _location;
  final ImageCapture _images;

  ApiClient? get accountApi => _api is ApiClient ? _api : null;
  String? citizenEmail;
  bool get isSignedIn => citizenEmail != null;
  bool get isAnonymousReport => accountApi?.anonymousReport ?? true;
  final Set<String> ownedCaseIds = {};
  String? _emailCaseId;

  void openEmailCaseIfOwned() {
    final id = _emailCaseId;
    if (tab != 2 || id == null || !ownedCaseIds.contains(id)) return;
    _emailCaseId = null;
    openTracking(id);
  }

  bool _draftIsAccountLinked = false;

  Future<void> signIn(String email, String password,
      {required bool create}) async {
    final session = await accountApi!.signIn(email, password, create: create);
    citizenEmail = session.email;
    await _sessions.save(session);
    notifyListeners();
  }

  Future<void> signOut() async {
    if (busy || locating || uploadingPhotos || trackBusy) return;
    if (_draftIsAccountLinked) await resetSession();
    accountApi?.citizenToken = null;
    citizenEmail = null;
    ownedCaseIds.clear();
    trackResult = null;
    trackQuery = '';
    trackError = null;
    await _sessions.clear();
    notifyListeners();
  }

  /// Restores a login saved on this device. An expired or rejected token
  /// is cleared so the next launch asks the citizen to sign in again.
  Future<void> restoreSession() async {
    final api = accountApi;
    if (api == null || citizenEmail != null) return;
    final saved = await _sessions.load();
    if (saved == null) return;
    final expiresAt = saved.expiresAt;
    if (expiresAt != null && !expiresAt.isAfter(DateTime.now().toUtc())) {
      await _sessions.clear();
      return;
    }
    api.citizenToken = saved.token;
    api.anonymousReport = false;
    try {
      citizenEmail = await api.currentEmail();
    } on ApiException catch (error) {
      if (error.statusCode == 401 || error.statusCode == 403) {
        api.citizenToken = null;
        api.anonymousReport = false;
        citizenEmail = null;
        await _sessions.clear();
        return;
      }
      // Keep the saved login when the phone is offline.
      citizenEmail = saved.email;
    } catch (_) {
      citizenEmail = saved.email;
    }
    notifyListeners();
  }

  void setAnonymousReport(bool value) {
    if (draftId != null || busy) return;
    accountApi?.anonymousReport = value;
    notifyListeners();
  }

  String languageCode;
  String? _speechLanguageHint;
  String composerText = '';
  String? micBanner;
  String? statusBanner;
  String? errorBanner;
  String? replyStage;
  bool retryable = false;
  bool busy = false;
  bool locating = false;
  bool uploadingPhotos = false;
  String? uploadProgressText;
  bool dictating = false;
  bool agentSpeaking = false;

  /// The reply is on screen and its first sentence is still being made.
  bool voiceLoading = false;
  bool voiceSession = false;
  bool _holdListenForPhoto = false;
  int _speakEpoch = 0;
  int _speechTurn = 0;
  final Map<String, Future<Uint8List?>> _clips = {};
  String _liveReply = '';
  String _spokenReply = '';
  String _liveSpeechLanguage = 'hi';
  Future<void>? _liveSpeech;
  Future<void>? _voiceReady;
  bool get hearing => voiceSession && _heardSpeech;
  bool _heardSpeech = false;
  bool _finishingVoiceTurn = false;
  int _listenMs = 0;
  int _quietMs = 0;
  int _wordsQuietMs = 0;
  String _lastPartial = '';

  /// Stop was pressed and the last words are still being converted.
  bool openingMic = false;
  bool finishingDictation = false;
  bool dictationReview = false;
  bool sidebarCollapsed = true;
  bool privacyRequested = false;
  double audioLevel = 0;
  Duration dictationElapsed = Duration.zero;

  /// Language heard in the current composer text; null when it was typed.
  String? detectedSpeechLang;
  String _beforeDictation = '';

  String? draftId;
  String? streamToken;
  DraftSessionResponse? session;
  ConfirmCommitResponse? submitted;
  final List<ChatTurn> turns = [];
  List<SavedReceipt> recentReceipts = [];
  Map<String, String> departments =
      Map<String, String>.from(AppConfig.departmentNames);

  /// 0 = complaint chat, 1 = tracking.
  int tab = 0;
  String trackQuery = '';
  GrievanceStatus? trackResult;
  String? trackError;
  bool trackBusy = false;

  Timer? _dictationTimer;
  Timer? _voiceWatch;
  Timer? _resumeTimer;
  Completer<void>? _resumeWait;
  String? _pendingRetryText;

  String t(String key) => Strings.of(languageCode, key);

  String get speakingLabel =>
      t(voiceLoading ? 'voiceLoading' : 'agentSpeaking');

  bool get canSend =>
      composerText.trim().isNotEmpty &&
      !busy &&
      !agentSpeaking &&
      !openingMic &&
      !dictating &&
      !finishingDictation;
  bool get showWelcome =>
      turns.isEmpty &&
      submitted == null &&
      !dictating &&
      !openingMic &&
      !voiceSession;
  bool get showConfirmCard =>
      session?.showConfirmCard == true && submitted == null;
  bool get showPrivacyShield => session?.showPrivacyShield == true;

  bool showLocationDetails = false;
  String? confirmedMapAddress;
  List<String> talukas = [];
  bool talukasUnavailable = false;
  bool _talukasRequested = false;

  Future<void> bootstrap() async {
    _warmWelcome();
    await restoreSession();
    recentReceipts = await _receipts.load();
    final fragment = Uri.splitQueryString(Uri.base.fragment);
    final verification = fragment['verify_email'];
    if (verification != null && accountApi != null) {
      try {
        await accountApi!.verifyEmail(verification);
        statusBanner = t('emailVerified');
      } on ApiException catch (error) {
        errorBanner = error.message;
      }
    }
    final accountCase = Uri.base.queryParameters['account_case'];
    if (accountApi != null &&
        accountCase != null &&
        RegExp(r'^GRV-\d{4}-\d{6}$').hasMatch(accountCase)) {
      _emailCaseId = accountCase;
      selectTab(2);
    }
    final grievance = Uri.base.queryParameters['grievance_id'];
    if (grievance != null && RegExp(r'^GRV-\d{4}-\d{6}$').hasMatch(grievance)) {
      openTracking(grievance);
    }
    try {
      final live = await _api.getDepartments();
      if (live.isNotEmpty) departments = live;
    } catch (_) {}
    notifyListeners();
  }

  Future<void> loadTalukas() async {
    if (_talukasRequested) return;
    _talukasRequested = true;
    try {
      final names = await _api.getTalukas();
      talukas = names;
      talukasUnavailable = names.isEmpty;
    } catch (_) {
      talukasUnavailable = true;
    }
    notifyListeners();
  }

  void setLanguage(String code) {
    languageCode = speechLanguage(code);
    _speechLanguageHint = languageCode;
    notifyListeners();
    // Load the woman voice for the new language before the next reply.
    unawaited(_tts?.prepare(languageCode) ?? Future<void>.value());
    _warmWelcome();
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

  /// A topic tap starts the agent conversation instead of only filling the box.
  Future<void> startTopic(String text, {bool privacy = false}) async {
    if (busy || openingMic || finishingDictation || agentSpeaking) return;
    if (dictating) await _pauseVoiceListen();
    privacyRequested = privacy;
    await sendText(text);
    await _resumeVoiceListen();
  }

  /// Mic starts a voice chat: listen, send after a pause, let the agent speak,
  /// then listen again. Tapping the mic during a session ends it.
  Future<void> toggleVoiceChat() async {
    if (voiceSession || dictating || openingMic) {
      await endVoiceSession();
      return;
    }
    if (agentSpeaking) {
      await _interruptSpeech();
    }
    if (busy) return;
    // After a grievance is filed, the mic starts the next complaint instead of
    // ignoring the tap.
    if (submitted != null) {
      await resetSession();
    }
    voiceSession = true;
    micBanner = null;
    notifyListeners();
    if (turns.isEmpty) {
      await _speakAgent(t('voiceWelcome'), languageCode);
      if (!voiceSession) return;
    }
    await _beginVoiceListen();
  }

  Future<void> endVoiceSession() async {
    voiceSession = false;
    _finishingVoiceTurn = false;
    _cancelResumeWait();
    _stopVoiceWatch();
    await _interruptSpeech();
    await cancelDictation();
  }

  Future<void> startDictation() async {
    if (busy || openingMic || dictating || finishingDictation) return;
    _beforeDictation = composerText.trim();
    micBanner = null;
    dictationReview = false;
    // "Listening" is shown only once audio is being captured, so the first
    // words are not spoken into a microphone that is still opening.
    openingMic = true;
    // The microphone takes the audio session, so speech must prepare again.
    _voiceReady = null;
    dictationElapsed = Duration.zero;
    _dictationTimer?.cancel();
    notifyListeners();
    try {
      await _speech.start(
        languageHint: _speechLanguageHint,
        onPartial: (partial, language) {
          composerText = _withDictation(partial);
          detectedSpeechLang = language ?? detectedSpeechLang;
          final spoken = partial.trim();
          // The same words can arrive again while the mic is still open.
          // Only new words mean the citizen is still speaking.
          if (voiceSession && spoken.isNotEmpty && spoken != _lastPartial) {
            _lastPartial = spoken;
            _wordsQuietMs = 0;
            _markSpeechHeard();
          }
          notifyListeners();
        },
        onLevel: (level) {
          audioLevel = level.clamp(0, 1);
          // Same gate as the old voice chat: louder than about −34 dB.
          if (voiceSession && audioLevel >= 0.38) {
            _markSpeechHeard();
          }
          notifyListeners();
        },
      );
      if (!openingMic) return; // cancelled meanwhile
      openingMic = false;
      dictating = true;
      _dictationTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        dictationElapsed += const Duration(seconds: 1);
        notifyListeners();
      });
      if (voiceSession) {
        final heard = _heardSpeech;
        _startVoiceWatch();
        if (heard) _markSpeechHeard();
      }
      notifyListeners();
    } on SpeechCaptureException catch (e) {
      openingMic = false;
      micBanner = e.code == SpeechCaptureError.denied
          ? t('micDenied')
          : t('speechFailed');
      notifyListeners();
    } catch (_) {
      openingMic = false;
      micBanner = t('speechFailed');
      notifyListeners();
    }
  }

  /// Stops dictation capture and keeps the transcript editable. Does not send.
  Future<void> stopDictation() async {
    if (!dictating) return;
    dictating = false;
    finishingDictation = true;
    _dictationTimer?.cancel();
    notifyListeners();
    try {
      final result = await _speech.stop();
      if (!finishingDictation) return; // cancelled meanwhile
      if (result.transcript.trim().isNotEmpty) {
        composerText = _withDictation(result.transcript);
        detectedSpeechLang = result.language ?? detectedSpeechLang;
      }
      dictationReview = composerText.trim().isNotEmpty;
    } on SpeechCaptureException catch (e) {
      if (composerText.trim().isEmpty) {
        micBanner = e.code == SpeechCaptureError.denied
            ? t('micDenied')
            : t('speechFailed');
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
    finishingDictation = false;
    notifyListeners();
  }

  /// Dictation is added after anything already typed.
  String _withDictation(String spoken) =>
      '$_beforeDictation ${spoken.trim()}'.trim();

  Future<void> cancelDictation() async {
    openingMic = false;
    dictating = false;
    finishingDictation = false;
    dictationReview = false;
    composerText = voiceSession ? '' : _beforeDictation;
    detectedSpeechLang = null;
    _dictationTimer?.cancel();
    _stopVoiceWatch();
    await _speech.cancel();
    notifyListeners();
  }

  Future<void> _beginVoiceListen() async {
    if (!voiceSession || busy || agentSpeaking || submitted != null) return;
    _beforeDictation = '';
    composerText = '';
    await startDictation();
  }

  Future<void> _pauseVoiceListen() async {
    _stopVoiceWatch();
    if (dictating || openingMic) {
      openingMic = false;
      dictating = false;
      await _speech.cancel();
    }
  }

  Future<void> _resumeVoiceListen() async {
    if (!voiceSession ||
        busy ||
        agentSpeaking ||
        submitted != null ||
        _holdListenForPhoto) {
      return;
    }
    final waiter = Completer<void>();
    _resumeWait = waiter;
    _resumeTimer?.cancel();
    _resumeTimer = Timer(const Duration(milliseconds: 350), () {
      if (!waiter.isCompleted) waiter.complete();
    });
    await waiter.future;
    if (!voiceSession || dictating || busy || agentSpeaking) return;
    await _beginVoiceListen();
  }

  void _cancelResumeWait() {
    _resumeTimer?.cancel();
    _resumeTimer = null;
    final waiter = _resumeWait;
    _resumeWait = null;
    if (waiter != null && !waiter.isCompleted) waiter.complete();
  }

  void _markSpeechHeard() {
    _heardSpeech = true;
    _quietMs = 0;
  }

  void _startVoiceWatch() {
    _stopVoiceWatch();
    _heardSpeech = false;
    _listenMs = 0;
    _quietMs = 0;
    _wordsQuietMs = 0;
    _lastPartial = composerText.trim();
    _voiceWatch = Timer.periodic(const Duration(milliseconds: 160), (_) {
      if (!voiceSession || !dictating || _finishingVoiceTurn) return;
      _listenMs += 160;
      if (_heardSpeech) {
        _quietMs += 160;
        _wordsQuietMs += 160;
      }
      if (!_heardSpeech && _listenMs >= 10000) {
        micBanner = t('voiceNoSpeech');
        unawaited(endVoiceSession());
        return;
      }
      // Stop 3 seconds after the last new words, even if the mic level flickers.
      final spokeRecently = composerText.trim().isNotEmpty;
      final silenceDone = _quietMs >= 3000 || _wordsQuietMs >= 3000;
      if (_heardSpeech && spokeRecently && silenceDone) {
        unawaited(_finishVoiceTurn());
        return;
      }
      if (_listenMs >= 45000) {
        unawaited(_finishVoiceTurn());
      }
    });
  }

  void _stopVoiceWatch() {
    _voiceWatch?.cancel();
    _voiceWatch = null;
  }

  Future<void> _finishVoiceTurn() async {
    if (!voiceSession || _finishingVoiceTurn || !dictating) return;
    _finishingVoiceTurn = true;
    _stopVoiceWatch();
    await stopDictation();
    final text = composerText.trim();
    composerText = '';
    dictationReview = false;
    if (text.isEmpty) {
      micBanner = t('voiceNoSpeech');
      _finishingVoiceTurn = false;
      notifyListeners();
      await _resumeVoiceListen();
      return;
    }
    await sendText(text);
    _finishingVoiceTurn = false;
    if (!voiceSession) return;
    if (errorBanner != null) {
      await _speakAgent(errorBanner!, languageCode);
    }
    await _resumeVoiceListen();
  }

  Future<void> sendComposer() async {
    final text = composerText.trim();
    if (!canSend) return;
    composerText = '';
    dictationReview = false;
    await sendText(text);
  }

  Future<void> sendText(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || busy) return;
    if (agentSpeaking) unawaited(_interruptSpeech());
    final turn = ++_speechTurn;
    busy = true;
    errorBanner = null;
    statusBanner = null;
    micBanner = null;
    retryable = false;
    _pendingRetryText = trimmed;
    turns.add(ChatTurn(text: trimmed, fromUser: true));
    turns.add(ChatTurn(text: '', fromUser: false, pending: true));
    replyStage = 'reading';
    notifyListeners();
    // Leave the microphone session and load the voice while the reply is generated.
    _voiceReady = _tts?.prepare(languageCode);
    if (_voiceReady != null) unawaited(_voiceReady!);
    _liveReply = '';
    _spokenReply = '';
    _liveSpeechLanguage = languageCode;
    _liveSpeech = null;

    try {
      final replyLanguage = detectedSpeechLang ?? languageCode;
      final accountLinked = isSignedIn && !isAnonymousReport;
      var streamed = '';
      final resp = await _api.streamChat(
        text: trimmed,
        languageCode: replyLanguage,
        privacyRequested: privacyRequested,
        draftId: draftId,
        streamToken: streamToken,
        onProgress: (stage) {
          replyStage = stage;
          notifyListeners();
        },
        onDelta: (chunk) {
          streamed += chunk;
          if (turns.isNotEmpty && turns.last.pending) {
            turns[turns.length - 1] =
                ChatTurn(text: streamed, fromUser: false, pending: true);
          }
          notifyListeners();
          if (turn != _speechTurn) return;
          // Start speaking as soon as the first finished sentence arrives, and
          // request later sentences while that one is still playing.
          _liveReply = finishedSpeech(streamed);
          if (_liveReply.length <= _spokenReply.length) return;
          _liveSpeech ??=
              _speakLiveReply(turn).whenComplete(() => _liveSpeech = null);
          _warmClips(
            speechPieces(_liveReply.substring(_spokenReply.length)),
            _liveSpeechLanguage,
          );
        },
      );
      if (draftId == null) {
        _draftIsAccountLinked = accountLinked;
        draftId = resp.draftId;
        streamToken = resp.streamToken ?? streamToken;
      }
      replyStage = null;
      _showSession(resp);
      _pendingRetryText = null;
      detectedSpeechLang = null;
      busy = false;
      notifyListeners();
      if (turn != _speechTurn) return;
      final language = resp.detectedLanguage ?? languageCode;
      _warmClips(speechPieces(_unspoken(resp.agentText)), language);
      await _liveSpeech;
      if (turn != _speechTurn) return;
      await _speakAgent(_unspoken(resp.agentText), language);
    } on ApiException catch (e) {
      await _interruptSpeech();
      _failTurn(e.isRateLimited ? t('rateLimited') : e.message, retry: true);
    } catch (_) {
      await _interruptSpeech();
      _failTurn(t('networkError'), retry: true);
    } finally {
      _releaseBusyIfIdle();
      notifyListeners();
    }
  }

  /// Reply text that the live speech has not covered yet.
  String _unspoken(String reply) {
    final full = reply.trim();
    final spoken = _spokenReply.trim();
    return full.startsWith(spoken) ? full.substring(spoken.length).trim() : '';
  }

  Future<void> _speakLiveReply(int turn) async {
    while (turn == _speechTurn) {
      final pending = _liveReply;
      if (pending.length <= _spokenReply.length) return;
      final next = pending.substring(_spokenReply.length);
      _spokenReply = pending;
      if (next.trim().isEmpty) continue;
      await _speakAgent(next, _liveSpeechLanguage);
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
    await sendText(text);
  }

  Future<void> editDetails(String correction) async {
    if (busy ||
        submitted != null ||
        draftId == null ||
        streamToken == null ||
        correction.trim().isEmpty) {
      return;
    }
    if (voiceSession) await _pauseVoiceListen();
    await sendText(correction);
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  Future<void> shareCurrentLocation() async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    locating = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final position = await _location.capture(
        highAccuracy: session?.draftCard.locationSource == 'GPS',
      );
      final resp = await _api.shareLocation(
        draftId: draftId!,
        streamToken: streamToken!,
        latitude: position.latitude,
        longitude: position.longitude,
        accuracyMeters: position.accuracyMeters,
      );
      turns.add(ChatTurn(text: t('locationShared'), fromUser: true));
      _showSession(resp);
      if (resp.shouldConfirmLocationDetails ||
          ((resp.googleAddressSuggestion ?? '').trim().isNotEmpty &&
              resp.missingExactPlace)) {
        showLocationDetails = true;
        unawaited(loadTalukas());
      }
      locating = false;
      busy = false;
      notifyListeners();
      await _speakShownSession(resp);
    } on LocationCaptureException catch (e) {
      switch (e.code) {
        case LocationCaptureError.serviceDisabled:
          statusBanner = t('locationDisabled');
          await _location.openLocationSettings();
          break;
        case LocationCaptureError.timeout:
          statusBanner = t('locationTimeout');
          break;
        case LocationCaptureError.insecureContext:
          statusBanner = t('locationInsecure');
          break;
        case LocationCaptureError.permissionDenied:
        case LocationCaptureError.permissionDeniedForever:
          statusBanner = t('locationDenied');
          await _location.openSettings();
          break;
        case LocationCaptureError.unknown:
          statusBanner = t('locationUnavailable');
          break;
      }
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      statusBanner = t('locationDenied');
    } finally {
      locating = false;
      _releaseBusyIfIdle();
      notifyListeners();
    }
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  void focusManualLocation() {
    showLocationDetails = !showLocationDetails;
    if (showLocationDetails) unawaited(loadTalukas());
    notifyListeners();
  }

  Future<void> saveLocationDetails({
    required String taluka,
    required String address,
    required String landmark,
    required bool confirmSuggestion,
  }) async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final resp = await _api.editDraft(
        draftId: draftId!,
        streamToken: streamToken!,
        changes: {
          'broad_location_taluka': taluka.trim(),
          if (confirmSuggestion)
            'confirm_suggested_location': true
          else
            'address': address.trim(),
          'nearby_landmark': landmark.trim(),
        },
      );
      final suggestion = session?.googleAddressSuggestion;
      turns.add(ChatTurn(
        text: confirmSuggestion
            ? t('useSuggestedLocation')
            : _locationReply(taluka, address, landmark),
        fromUser: true,
      ));
      _showSession(resp);
      confirmedMapAddress = confirmSuggestion ? suggestion : null;
      showLocationDetails = false;
      busy = false;
      notifyListeners();
      await _speakShownSession(resp);
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('networkError');
    } finally {
      _releaseBusyIfIdle();
      notifyListeners();
    }
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  Future<void> requestLocationReview() async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final resp = await _api.requestLocationReview(
        draftId: draftId!,
        streamToken: streamToken!,
      );
      turns.add(ChatTurn(text: t('unknownExactLocation'), fromUser: true));
      _showSession(resp);
      showLocationDetails = false;
      busy = false;
      notifyListeners();
      await _speakShownSession(resp);
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('networkError');
    } finally {
      _releaseBusyIfIdle();
      notifyListeners();
    }
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  String _locationReply(String taluka, String address, String landmark) {
    final spot = [
      address.trim(),
      if (landmark.trim().isNotEmpty) 'near ${landmark.trim()}',
    ].where((part) => part.isNotEmpty).join(' ');
    return '$spot, ${taluka.trim()} taluka';
  }

  Future<void> attachPhoto({bool camera = false}) =>
      attachPhotos(camera: camera);

  Future<void> attachPhotos({bool camera = false}) async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    final currentCount = session?.attachments.length ?? 0;
    final remaining = _maxPhotos - currentCount;
    if (remaining <= 0) {
      statusBanner = t('maxPhotosReached');
      notifyListeners();
      if (voiceSession) await _resumeVoiceListen();
      return;
    }

    errorBanner = null;
    statusBanner = null;
    List<PickedPhoto> picked = const [];
    try {
      if (camera) {
        final one = await _images.pickCamera();
        if (one != null) picked = [one];
      } else {
        picked = await _images.pickGallery(maxCount: remaining);
      }
    } catch (_) {
      statusBanner = t('networkError');
      notifyListeners();
      if (voiceSession) await _resumeVoiceListen();
      return;
    }
    if (picked.isEmpty) {
      if (voiceSession) await _resumeVoiceListen();
      return;
    }

    final valid = <PickedPhoto>[];
    var skippedTooLarge = false;
    for (final photo in picked.take(remaining)) {
      if (photo.bytes.length > _maxPhotoBytes) {
        skippedTooLarge = true;
      } else {
        valid.add(photo);
      }
    }
    if (skippedTooLarge) {
      statusBanner = t('photoTooLarge');
    }
    if (valid.isEmpty) {
      notifyListeners();
      if (voiceSession) await _resumeVoiceListen();
      return;
    }

    busy = true;
    uploadingPhotos = true;
    notifyListeners();
    try {
      for (var i = 0; i < valid.length; i++) {
        final photo = valid[i];
        uploadProgressText = '${t('uploadingPhoto')} ${i + 1}/${valid.length}…';
        notifyListeners();
        final resp = await _api.uploadAttachment(
          draftId: draftId!,
          streamToken: streamToken!,
          bytes: photo.bytes,
          filename: photo.filename,
          mimeType: photo.mimeType,
        );
        // Keep thumbnails synced without repeating the agent bubble on every upload.
        session = resp;
        notifyListeners();
      }
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('photoUploadFailed');
    } finally {
      uploadingPhotos = false;
      uploadProgressText = null;
      _releaseBusyIfIdle();
      notifyListeners();
    }
    _holdListenForPhoto = false;
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  Future<void> removeAttachment(String attachmentId) async {
    if (busy || draftId == null || streamToken == null) return;
    busy = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final resp = await _api.deleteAttachment(
        draftId: draftId!,
        streamToken: streamToken!,
        attachmentId: attachmentId,
      );
      session = resp;
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('networkError');
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> finishPhotos() async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final count = session?.attachments.length ?? 0;
      final resp = await _api.finishAttachments(
        draftId: draftId!,
        streamToken: streamToken!,
      );
      if (count > 0) {
        turns.add(ChatTurn(
          text: '${t('photosCount')}: $count/$_maxPhotos',
          fromUser: true,
        ));
      }
      _showSession(resp);
      busy = false;
      notifyListeners();
      await _speakShownSession(resp);
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('networkError');
    } finally {
      _releaseBusyIfIdle();
      notifyListeners();
    }
    _holdListenForPhoto = false;
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  Future<void> skipPhotos() async {
    if (busy || draftId == null || streamToken == null) return;
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    errorBanner = null;
    statusBanner = null;
    notifyListeners();
    try {
      final resp = await _api.skipAttachments(
        draftId: draftId!,
        streamToken: streamToken!,
      );
      turns.add(ChatTurn(text: t('skipPhoto'), fromUser: true));
      _showSession(resp);
      busy = false;
      notifyListeners();
      await _speakShownSession(resp);
    } on ApiException catch (e) {
      errorBanner = e.message;
    } catch (_) {
      errorBanner = t('networkError');
    } finally {
      _releaseBusyIfIdle();
      notifyListeners();
    }
    _holdListenForPhoto = false;
    if (voiceSession && submitted == null) await _resumeVoiceListen();
  }

  String previewUrl(DraftAttachment attachment) {
    return _api.attachmentUrl(attachment.previewUrl, streamToken: streamToken);
  }

  Future<void> confirmDraft() async {
    if (busy || draftId == null || streamToken == null || submitted != null) {
      return;
    }
    if (voiceSession) await _pauseVoiceListen();
    busy = true;
    notifyListeners();
    try {
      final result =
          await _api.confirm(draftId: draftId!, streamToken: streamToken!);
      submitted = result;
      if (_draftIsAccountLinked) {
        ownedCaseIds.add(result.grievanceId);
      } else {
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
      }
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
    final filed = submitted;
    if (filed != null && voiceSession) {
      await _speakAgent(
        '${t('submitted')}. ${filed.grievanceId}',
        languageCode,
      );
      await endVoiceSession();
    } else if (voiceSession) {
      await _resumeVoiceListen();
    }
  }

  void selectTab(int index) {
    if (tab == index) return;
    if (voiceSession || dictating) unawaited(endVoiceSession());
    tab = index;
    notifyListeners();
  }

  /// Opens the tracking page, looking up [grievanceId] when given.
  void openTracking([String grievanceId = '']) {
    selectTab(1);
    if (grievanceId.isNotEmpty) unawaited(lookup(grievanceId));
  }

  /// Quiet refresh of the case on screen; failures keep what is shown.
  Future<void> refreshTrack() async {
    final shown = trackResult;
    if (shown == null || trackBusy) return;
    try {
      final latest = await _api.getGrievance(shown.grievanceId);
      if (trackBusy || trackResult?.grievanceId != latest.grievanceId) return;
      trackResult = latest;
      notifyListeners();
    } catch (_) {}
  }

  Future<void> lookup(String rawId) async {
    trackQuery = rawId.trim();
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

  String? receiptTokenFor(String grievanceId) {
    for (final item in recentReceipts) {
      if (item.grievanceId == grievanceId && item.receiptToken.isNotEmpty) {
        return item.receiptToken;
      }
    }
    if (submitted?.grievanceId == grievanceId &&
        (submitted?.receiptToken.isNotEmpty ?? false)) {
      return submitted!.receiptToken;
    }
    return null;
  }

  Future<void> sendTrackFeedback(String decision,
      {String? overrideReceiptToken}) async {
    final status = trackResult;
    if (status == null) return;
    final token =
        (overrideReceiptToken != null && overrideReceiptToken.trim().isNotEmpty)
            ? overrideReceiptToken.trim()
            : receiptTokenFor(status.grievanceId);
    if ((token == null || token.isEmpty) &&
        !ownedCaseIds.contains(status.grievanceId)) {
      trackError = t('receiptRequired');
      notifyListeners();
      return;
    }
    trackBusy = true;
    trackError = null;
    notifyListeners();
    try {
      await _api.sendFeedback(
        grievanceId: status.grievanceId,
        decision: decision,
        receiptToken: token ?? '',
      );
      trackResult = await _api.getGrievance(status.grievanceId);
    } on ApiException catch (e) {
      trackError = e.message;
    } catch (_) {
      trackError = t('networkError');
    } finally {
      trackBusy = false;
      notifyListeners();
    }
  }

  Future<void> resetSession() async {
    tab = 0;
    voiceSession = false;
    _cancelResumeWait();
    _stopVoiceWatch();
    await _speech.cancel();
    await _interruptSpeech();
    draftId = null;
    _draftIsAccountLinked = false;
    streamToken = null;
    session = null;
    submitted = null;
    turns.clear();
    composerText = '';
    privacyRequested = false;
    dictating = false;
    finishingDictation = false;
    detectedSpeechLang = null;
    _dictationTimer?.cancel();
    dictationReview = false;
    locating = false;
    showLocationDetails = false;
    confirmedMapAddress = null;
    uploadingPhotos = false;
    uploadProgressText = null;
    errorBanner = null;
    statusBanner = null;
    micBanner = null;
    _holdListenForPhoto = false;
    notifyListeners();
  }

  void _showSession(DraftSessionResponse resp) {
    final previous = session;
    session = resp;
    if (previous?.draftId != resp.draftId ||
        previous?.draftCard.latitude != resp.draftCard.latitude ||
        previous?.draftCard.longitude != resp.draftCard.longitude ||
        (resp.draftCard.address ?? '').isNotEmpty ||
        resp.missingExactPlace) {
      confirmedMapAddress = null;
    }
    if (!resp.wantsLocation) showLocationDetails = false;
    turns.removeWhere((t) => t.pending);
    final text = resp.agentText;
    if (text.isNotEmpty) {
      turns.add(ChatTurn(
        text: text,
        fromUser: false,
        languageBadge: resp.languageBadge,
      ));
    }
    if (resp.wantsImages) {
      _holdListenForPhoto = true;
      unawaited(_pauseVoiceListen());
    }
    notifyListeners();
  }

  Future<void> _speakShownSession(DraftSessionResponse resp) async {
    final text = resp.agentText;
    if (text.isEmpty) return;
    await _speakAgent(text, resp.detectedLanguage ?? languageCode);
  }

  void _releaseBusyIfIdle() {
    if (locating || uploadingPhotos) return;
    busy = false;
  }

  Future<void> _interruptSpeech() async {
    _speakEpoch++;
    _speechTurn++;
    await _tts?.stop();
    agentSpeaking = false;
    voiceLoading = false;
    notifyListeners();
  }

  /// Hindi speaks at once on the phone voice, with Deepgram as the backup.
  /// Other languages use Deepgram, one sentence after another, and the phone's
  /// woman voice finishes the reply if a sentence fails or takes too long.
  Future<void> _speakAgent(String text, String language) async {
    final tts = _tts;
    if (tts == null || text.trim().isEmpty) return;
    final epoch = ++_speakEpoch;
    final code = speechLanguage(language);
    final pieces = speechPieces(text);
    // The microphone stays closed while the first sentence is being made.
    final phoneFirst = _phoneVoiceFirst.contains(code);
    agentSpeaking = true;
    voiceLoading = !phoneFirst;
    notifyListeners();
    _warmClips(pieces, code);
    try {
      try {
        await (_voiceReady ??= tts.prepare(code));
      } catch (_) {
        // A clip can still play if the phone voice could not be loaded.
      }
      if (epoch != _speakEpoch) return;
      if (phoneFirst) {
        try {
          await tts.speakText(text, code);
          return;
        } catch (_) {
          if (epoch != _speakEpoch) return;
        }
      }
      for (var i = 0; i < pieces.length; i++) {
        if (epoch != _speakEpoch) return;
        _warmClips(pieces.sublist(i), code, backup: true);
        final bytes = await _clip(pieces[i], code)
            .timeout(_clipWait, onTimeout: () => null);
        if (epoch != _speakEpoch) return;
        if (voiceLoading) {
          voiceLoading = false;
          notifyListeners();
        }
        if (bytes != null) {
          try {
            await tts.speak(bytes);
            continue;
          } catch (_) {
            if (epoch != _speakEpoch) return;
          }
        }
        try {
          // Finish on one voice instead of switching between sentences.
          await tts.speakText(pieces.sublist(i).join(' '), code);
          return;
        } catch (_) {
          if (epoch != _speakEpoch) return;
          // This phone has no woman voice, so keep waiting for the clip.
          final late = await _clip(pieces[i], code);
          if (epoch != _speakEpoch) return;
          if (late != null) await tts.speak(late);
        }
      }
    } catch (_) {
      // The written reply is already in the chat if speech playback fails.
    } finally {
      if (epoch == _speakEpoch) {
        agentSpeaking = false;
        voiceLoading = false;
        notifyListeners();
      }
    }
  }

  /// The first tap on the mic plays this line, so have it ready beforehand.
  void _warmWelcome() =>
      _warmClips(speechPieces(t('voiceWelcome')), languageCode);

  void _warmClips(List<String> pieces, String language, {bool backup = false}) {
    if (_tts == null) return;
    final code = speechLanguage(language);
    if (!backup && _phoneVoiceFirst.contains(code)) return;
    for (final piece in pieces.take(_clipsAhead)) {
      unawaited(_clip(piece, code));
    }
  }

  /// Deepgram audio for one sentence, or null when it could not be made.
  Future<Uint8List?> _clip(String piece, String code) {
    final key = '$code|$piece';
    final clip = _clips.remove(key) ?? _fetchClip(key, piece, code);
    _clips[key] = clip;
    if (_clips.length > _maxSavedClips) _clips.remove(_clips.keys.first);
    return clip;
  }

  Future<Uint8List?> _fetchClip(String key, String piece, String code) async {
    try {
      final bytes = await _api.synthesize(piece, code);
      if (bytes.isNotEmpty) return bytes;
    } catch (_) {}
    // Forget a failed clip so the same line can be tried again later.
    unawaited(Future<void>.microtask(() => _clips.remove(key)));
    return null;
  }

  void _failTurn(String message, {required bool retry}) {
    turns.removeWhere((t) => t.pending);
    replyStage = null;
    errorBanner = message;
    retryable = retry;
    if (_pendingRetryText != null) {
      composerText = _pendingRetryText!;
    }
  }

  @override
  void dispose() {
    _dictationTimer?.cancel();
    _cancelResumeWait();
    _stopVoiceWatch();
    unawaited(_speech.dispose());
    unawaited(_tts?.dispose() ?? Future<void>.value());
    _api.close();
    super.dispose();
  }
}
