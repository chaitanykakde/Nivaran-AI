import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:speech_to_text/speech_recognition_result.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;

import '../api/api_client.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../widgets/chat_bubble.dart';
import '../widgets/draft_card.dart';
import '../widgets/mic_button.dart';
import '../widgets/taluka_dropdown.dart';

/// Audio-first conversational grievance intake.
///
/// PRIVACY: the microphone drives the on-device [stt.SpeechToText] recognizer.
/// Only the recognized *transcript* is ever sent to the API — raw audio is
/// never recorded, stored, or uploaded.
class IntakeScreen extends StatefulWidget {
  const IntakeScreen({super.key});

  @override
  State<IntakeScreen> createState() => _IntakeScreenState();
}

class _ChatItem {
  _ChatItem(this.text, {required this.fromUser, this.pending = false});
  final String text;
  final bool fromUser;
  final bool pending;
}

class _IntakeScreenState extends State<IntakeScreen> {
  final ApiClient _api = ApiClient();
  final stt.SpeechToText _speech = stt.SpeechToText();
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scroll = ScrollController();

  final List<_ChatItem> _items = [];

  // Session state (held only in memory for the life of this screen).
  String? _draftId;
  String? _streamToken;
  DraftSessionResponse? _session;
  ConfirmCommitResponse? _submitted;

  List<String> _talukas = const [];
  bool _privacyRequested = false;
  bool _busy = false;
  bool _speechAvailable = false;
  bool _speechInitTried = false;
  bool _listening = false;
  String _partial = '';

  @override
  void initState() {
    super.initState();
    _prefetchTalukas();
  }

  @override
  void dispose() {
    _speech.cancel();
    _api.close();
    _textController.dispose();
    _scroll.dispose();
    super.dispose();
  }

  AppState get _state => context.read<AppState>();
  String _t(String k) => _state.t(k);

  Future<void> _prefetchTalukas() async {
    try {
      final t = await _api.getTalukas();
      if (mounted) setState(() => _talukas = t);
    } catch (_) {
      // Non-fatal; dropdown falls back to empty until retried.
    }
  }

  // --- Speech ------------------------------------------------------------

  Future<void> _ensureSpeech() async {
    if (_speechInitTried) return;
    _speechInitTried = true;
    try {
      _speechAvailable = await _speech.initialize(
        onStatus: (status) {
          if ((status == 'notListening' || status == 'done') && _listening) {
            _stopListening();
          }
        },
        onError: (err) {
          if (_listening) _stopListening();
        },
      );
    } catch (_) {
      _speechAvailable = false;
    }
    if (mounted) setState(() {});
  }

  Future<void> _toggleMic() async {
    if (_busy) return;
    if (_listening) {
      await _stopListening(send: true);
      return;
    }
    await _ensureSpeech();
    if (!_speechAvailable) {
      _snack(_t('speechUnavailable'));
      return;
    }
    setState(() {
      _partial = '';
      _listening = true;
    });
    await _speech.listen(
      onResult: _onSpeechResult,
      localeId: _state.language.speechLocale,
      listenFor: const Duration(seconds: 60),
      pauseFor: const Duration(seconds: 4),
      listenOptions: stt.SpeechListenOptions(
        partialResults: true,
        cancelOnError: true,
        listenMode: stt.ListenMode.dictation,
      ),
    );
  }

  void _onSpeechResult(SpeechRecognitionResult result) {
    setState(() => _partial = result.recognizedWords);
  }

  Future<void> _stopListening({bool send = false}) async {
    await _speech.stop();
    final text = _partial.trim();
    setState(() => _listening = false);
    if (send && text.isNotEmpty) {
      _submitText(text);
    }
    setState(() => _partial = '');
  }

  // --- Sending -----------------------------------------------------------

  void _sendTyped() {
    final text = _textController.text.trim();
    if (text.isEmpty) {
      _snack(_t('emptyInput'));
      return;
    }
    _textController.clear();
    _submitText(text);
  }

  Future<void> _submitText(String text) async {
    if (_busy) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _items.add(_ChatItem(text, fromUser: true));
      _items.add(_ChatItem('', fromUser: false, pending: true));
      _busy = true;
    });
    _scrollToEnd();

    try {
      final DraftSessionResponse resp;
      if (_draftId == null || _streamToken == null) {
        resp = await _api.startSession(
          text: text,
          languageCode: _state.language.code,
          privacyRequested: _privacyRequested,
        );
        _draftId = resp.draftId;
        // stream_token is only present here; keep it in memory.
        _streamToken = resp.streamToken ?? _streamToken;
      } else {
        resp = await _api.reply(
          draftId: _draftId!,
          streamToken: _streamToken!,
          text: text,
        );
      }
      _applyResponse(resp);
    } on ApiException catch (e) {
      _applyError(e.message);
    } catch (_) {
      _applyError('Something went wrong. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _applyResponse(DraftSessionResponse resp) {
    if (!mounted) return;
    setState(() {
      _removePending();
      _session = resp;
      for (final q in resp.questions) {
        _items.add(_ChatItem(q, fromUser: false));
      }
      if (resp.questions.isEmpty &&
          resp.status == DraftStatus.awaitingConfirm) {
        _items.add(_ChatItem(_t('reviewTitle'), fromUser: false));
      }
    });
    _scrollToEnd();
  }

  void _applyError(String message) {
    if (!mounted) return;
    setState(() {
      _removePending();
      _items.add(_ChatItem(message, fromUser: false));
    });
    _scrollToEnd();
  }

  void _removePending() {
    _items.removeWhere((i) => i.pending);
  }

  Future<void> _confirm() async {
    if (_busy || _draftId == null || _streamToken == null) return;
    setState(() => _busy = true);
    try {
      final result =
          await _api.confirm(draftId: _draftId!, streamToken: _streamToken!);
      if (!mounted) return;
      setState(() => _submitted = result);
      _scrollToEnd();
    } on ApiException catch (e) {
      _snack(e.message);
    } catch (_) {
      _snack('Could not submit. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _selectTaluka(String taluka) {
    _submitText(taluka);
  }

  void _scrollToEnd() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent + 200,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
      }
    });
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  // --- Build -------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final empty = _items.isEmpty && _submitted == null;

    return Scaffold(
      appBar: AppBar(
        title: Text(state.t('newComplaint')),
        actions: [
          if (!empty)
            IconButton(
              tooltip: state.t('startOver'),
              icon: const Icon(Icons.refresh_rounded),
              onPressed: _resetSession,
            ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: empty ? _emptyState(state) : _conversation(state),
            ),
            if (_submitted == null) _inputBar(state),
          ],
        ),
      ),
    );
  }

  // Large-mic hero shown before the conversation starts.
  Widget _emptyState(AppState state) {
    final scheme = Theme.of(context).colorScheme;
    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const SizedBox(height: 24),
          Text(
            state.t('tapToSpeak'),
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
          ),
          const SizedBox(height: 10),
          if (_listening)
            Text(state.t('listening'),
                style: TextStyle(color: scheme.error))
          else
            Text(state.t('stopListening'),
                style: TextStyle(
                    color: scheme.onSurfaceVariant.withValues(alpha: 0))),
          const SizedBox(height: 28),
          MicButton(
            listening: _listening,
            enabled: !_busy,
            onPressed: _toggleMic,
          ),
          const SizedBox(height: 28),
          if (_partial.isNotEmpty)
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: scheme.surfaceContainerHighest.withValues(alpha: 0.5),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Text(_partial,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodyLarge),
            ),
          const SizedBox(height: 28),
          Row(
            children: [
              Icon(Icons.lock_outline_rounded,
                  size: 18, color: scheme.onSurfaceVariant),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  state.t('noAudioStored'),
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _privacyRequested,
            onChanged: (v) => setState(() => _privacyRequested = v),
            title: Text(state.t('privacyRequested')),
            secondary: const Icon(Icons.shield_outlined),
          ),
        ],
      ),
    );
  }

  Widget _conversation(AppState state) {
    final session = _session;
    final showTaluka = _submitted == null &&
        session != null &&
        session.needsTaluka &&
        !_busy;
    final showConfirm = _submitted == null &&
        session != null &&
        session.status == DraftStatus.awaitingConfirm;

    return ListView(
      controller: _scroll,
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
      children: [
        for (final item in _items)
          ChatBubble(
            text: item.text,
            fromUser: item.fromUser,
            pending: item.pending,
            label: item.pending
                ? null
                : (item.fromUser ? state.t('you') : state.t('agent')),
          ),
        if (showTaluka) ...[
          const SizedBox(height: 10),
          TalukaDropdown(
            talukas: _talukas,
            label: state.t('selectTaluka'),
            hint: state.t('taluka'),
            enabled: !_busy,
            onSelected: _selectTaluka,
          ),
        ],
        if (showConfirm && session != null) ...[
          const SizedBox(height: 10),
          DraftCardView(card: session.draftCard, state: state),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: _busy ? null : _confirm,
            icon: _busy
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.check_circle_outline_rounded),
            label: Text(_busy ? state.t('submitting') : state.t('confirm')),
          ),
        ],
        if (_submitted != null) ...[
          const SizedBox(height: 10),
          _SubmittedCard(result: _submitted!, state: state),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () => Navigator.of(context).pop(),
            icon: const Icon(Icons.done_rounded),
            label: Text(state.t('done')),
          ),
        ],
      ],
    );
  }

  Widget _inputBar(AppState state) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
      decoration: BoxDecoration(
        color: scheme.surface,
        border: Border(
          top: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.5)),
        ),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (_listening || _partial.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                children: [
                  if (_listening) const ListeningBars(),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _partial.isEmpty ? state.t('listening') : _partial,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: scheme.onSurfaceVariant),
                    ),
                  ),
                ],
              ),
            ),
          Row(
            children: [
              _MiniMic(
                listening: _listening,
                enabled: !_busy,
                onPressed: _toggleMic,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _textController,
                  enabled: !_busy,
                  minLines: 1,
                  maxLines: 4,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => _sendTyped(),
                  decoration: InputDecoration(
                    hintText: _session != null
                        ? state.t('answerPrompt')
                        : state.t('typeHint'),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _busy ? null : _sendTyped,
                icon: const Icon(Icons.send_rounded),
              ),
            ],
          ),
        ],
      ),
    );
  }

  void _resetSession() {
    _speech.cancel();
    setState(() {
      _items.clear();
      _draftId = null;
      _streamToken = null;
      _session = null;
      _submitted = null;
      _partial = '';
      _listening = false;
      _busy = false;
    });
  }
}

class _MiniMic extends StatelessWidget {
  const _MiniMic({
    required this.listening,
    required this.enabled,
    required this.onPressed,
  });

  final bool listening;
  final bool enabled;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return IconButton.filledTonal(
      onPressed: enabled ? onPressed : null,
      isSelected: listening,
      style: IconButton.styleFrom(
        backgroundColor:
            listening ? scheme.errorContainer : scheme.secondaryContainer,
      ),
      icon: Icon(listening ? Icons.stop_rounded : Icons.mic_rounded),
    );
  }
}

/// Success card shown once a grievance is committed. Surfaces the ticket id and
/// the one-time receipt token with a "save this" note.
class _SubmittedCard extends StatelessWidget {
  const _SubmittedCard({required this.result, required this.state});

  final ConfirmCommitResponse result;
  final AppState state;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      color: scheme.primaryContainer.withValues(alpha: 0.4),
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.check_circle_rounded, color: scheme.primary),
                const SizedBox(width: 10),
                Text(
                  state.t('submittedTitle'),
                  style: Theme.of(context)
                      .textTheme
                      .titleMedium
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Text(state.t('yourTicket'),
                style: Theme.of(context).textTheme.labelMedium),
            const SizedBox(height: 4),
            _CopyRow(value: result.grievanceId, emphasize: true, state: state),
            const SizedBox(height: 16),
            Text(state.t('receiptLabel'),
                style: Theme.of(context).textTheme.labelMedium),
            const SizedBox(height: 4),
            _CopyRow(value: result.receiptToken, state: state),
            const SizedBox(height: 10),
            Row(
              children: [
                Icon(Icons.info_outline_rounded,
                    size: 16, color: scheme.onSurfaceVariant),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    state.t('receiptNote'),
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _CopyRow extends StatelessWidget {
  const _CopyRow({
    required this.value,
    required this.state,
    this.emphasize = false,
  });

  final String value;
  final AppState state;
  final bool emphasize;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 10, 6, 10),
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: scheme.outlineVariant),
      ),
      child: Row(
        children: [
          Expanded(
            child: SelectableText(
              value,
              style: emphasize
                  ? Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.5,
                      )
                  : Theme.of(context).textTheme.bodyMedium?.copyWith(
                        fontFamily: 'monospace',
                      ),
            ),
          ),
          IconButton(
            tooltip: state.t('copy'),
            icon: const Icon(Icons.copy_rounded, size: 18),
            onPressed: () {
              Clipboard.setData(ClipboardData(text: value));
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(content: Text(state.t('copied'))),
              );
            },
          ),
        ],
      ),
    );
  }
}
