import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/brand.dart';
import '../widgets/confirm_card.dart';
import '../widgets/receipt_card.dart';
import 'live_voice_view.dart';
import 'track_sheet.dart';

class IntakeShell extends StatefulWidget {
  const IntakeShell({super.key});

  @override
  State<IntakeShell> createState() => _IntakeShellState();
}

class _IntakeShellState extends State<IntakeShell> {
  final _composer = TextEditingController();
  final _scroll = ScrollController();
  final _composerFocus = FocusNode();
  IntakeController? _controller;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _controller = context.read<IntakeController>();
      _controller!.addListener(_syncComposer);
      _controller!.bootstrap();
    });
  }

  void _syncComposer() {
    if (!mounted) return;
    final text = context.read<IntakeController>().composerText;
    if (_composer.text != text) {
      _composer.value = TextEditingValue(
        text: text,
        selection: TextSelection.collapsed(offset: text.length),
      );
    }
  }

  @override
  void dispose() {
    _controller?.removeListener(_syncComposer);
    _composer.dispose();
    _scroll.dispose();
    _composerFocus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<IntakeController>();
    if (c.liveMode) {
      return Scaffold(
        body: LiveVoiceView(
          controller: c,
          onReviewCard: () async {
            await c.switchToChat();
          },
        ),
      );
    }

    final wide = MediaQuery.sizeOf(context).width >= AppTheme.desktopBreakpoint;
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: Row(
        children: [
          if (wide && !c.sidebarCollapsed) _Sidebar(controller: c),
          Expanded(
            child: Column(
              children: [
                _TopBar(
                  controller: c,
                  showMenu: wide,
                  onTrack: () => showTrackSheet(context, c),
                ),
                Expanded(
                  child: Align(
                    alignment: Alignment.topCenter,
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: AppTheme.chatMaxWidth),
                      child: c.showWelcome
                          ? _Welcome(controller: c)
                          : _Conversation(
                              controller: c,
                              scroll: _scroll,
                              onTrack: (id) => showTrackSheet(context, c, prefill: id),
                            ),
                    ),
                  ),
                ),
                Align(
                  alignment: Alignment.bottomCenter,
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: AppTheme.chatMaxWidth),
                    child: _ComposerBar(
                      controller: c,
                      textController: _composer,
                      focusNode: _composerFocus,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.controller,
    required this.onTrack,
    required this.showMenu,
  });

  final IntakeController controller;
  final VoidCallback onTrack;
  final bool showMenu;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 12, 8, 12),
      decoration: const BoxDecoration(
        color: Color(0xF2F8FAFC),
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        bottom: false,
        child: Row(
          children: [
            if (showMenu)
              IconButton(
                onPressed: controller.toggleSidebar,
                icon: const Icon(Icons.menu),
              ),
            const BrandMark(),
            const SizedBox(width: 8),
            if (MediaQuery.sizeOf(context).width >= 420)
              Flexible(
                child: Text(
                  controller.t('appTitle'),
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
                ),
              ),
            const Spacer(),
            LanguagePills(value: controller.languageCode, onChanged: controller.setLanguage),
            const SizedBox(width: 8),
            OutlinedButton(
              key: const Key('track-button'),
              onPressed: onTrack,
              style: OutlinedButton.styleFrom(
                minimumSize: const Size(0, 48),
                padding: const EdgeInsets.symmetric(horizontal: 8),
                visualDensity: VisualDensity.compact,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
              ),
              child: Text(
                MediaQuery.sizeOf(context).width < 420 ? 'Track' : controller.t('track'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Sidebar extends StatelessWidget {
  const _Sidebar({required this.controller});
  final IntakeController controller;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 280,
      decoration: const BoxDecoration(
        color: AppColors.surface,
        border: Border(right: BorderSide(color: AppColors.border)),
      ),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: 8),
          Row(
            children: [
              const BrandMark(),
              const SizedBox(width: 8),
              const Expanded(
                child: Text('Nivaran-AI', style: TextStyle(fontWeight: FontWeight.w700)),
              ),
              IconButton(
                onPressed: controller.toggleSidebar,
                icon: const Icon(Icons.chevron_left),
              ),
            ],
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const Key('new-grievance'),
            onPressed: controller.resetSession,
            icon: const Icon(Icons.add),
            label: Text(controller.t('newGrievance')),
            style: FilledButton.styleFrom(
              backgroundColor: AppColors.indigo,
              minimumSize: const Size.fromHeight(48),
            ),
          ),
          const SizedBox(height: 16),
          Text(controller.t('quickTrack'), style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          const SizedBox(height: 6),
          TextField(
            key: const Key('sidebar-track'),
            decoration: InputDecoration(
              hintText: controller.t('enterGrv'),
              prefixIcon: const Icon(Icons.search),
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
            onSubmitted: (v) => showTrackSheet(context, controller, prefill: v),
          ),
          const SizedBox(height: 18),
          Text(controller.t('recent'), style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          const SizedBox(height: 8),
          Expanded(
            child: controller.recentReceipts.isEmpty
                ? Text(controller.t('noReceipts'), style: const TextStyle(color: AppColors.muted))
                : ListView(
                    children: [
                      for (final r in controller.recentReceipts)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text('#${r.grievanceId}'),
                          subtitle: Text(r.categoryLabel ?? r.status),
                          trailing: Icon(
                            r.privacyMode == 'MASKED_RELAY' ? Icons.shield : Icons.circle,
                            size: 12,
                            color: r.privacyMode == 'MASKED_RELAY'
                                ? AppColors.shield
                                : AppColors.emerald,
                          ),
                          onTap: () => showTrackSheet(context, controller, prefill: r.grievanceId),
                        ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _Welcome extends StatelessWidget {
  const _Welcome({required this.controller});
  final IntakeController controller;

  @override
  Widget build(BuildContext context) {
    final cards = [
      (Icons.water_drop, controller.t('waterTitle'), controller.t('waterBody'),
          'There is a water pipeline leak in my area. ', false, AppColors.indigoSoft, AppColors.indigo),
      (Icons.lightbulb_outline, controller.t('roadTitle'), controller.t('roadBody'),
          'The streetlight is not working and the road is damaged near ', false, AppColors.indigoSoft, AppColors.indigo),
      (Icons.cleaning_services_outlined, controller.t('drainTitle'), controller.t('drainBody'),
          'The drain is blocked and garbage is not being picked up near ', false, AppColors.indigoSoft, AppColors.indigo),
      (Icons.shield_outlined, controller.t('safetyTitle'), controller.t('safetyBody'),
          'I need to file a confidential safety report. ', true, AppColors.shield, Colors.white),
    ];
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 28, 20, 20),
      children: [
        const Center(child: BrandMark(size: 56)),
        const SizedBox(height: 16),
        Text(
          controller.t('hero'),
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w700, height: 1.2),
        ),
        const SizedBox(height: 8),
        Text(
          controller.t('heroSub'),
          textAlign: TextAlign.center,
          style: const TextStyle(color: AppColors.muted, height: 1.4),
        ),
        const SizedBox(height: 24),
        LayoutBuilder(
          builder: (context, box) {
            final twoCol = box.maxWidth >= 560;
            return Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                for (final card in cards)
                  SizedBox(
                    width: twoCol ? (box.maxWidth - 12) / 2 : box.maxWidth,
                    child: InkWell(
                      key: Key('prompt-${card.$2}'),
                      onTap: () => controller.prefillPrompt(card.$4, privacy: card.$5),
                      borderRadius: BorderRadius.circular(16),
                      child: Container(
                        constraints: const BoxConstraints(minHeight: 72),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.surface,
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 40,
                              height: 40,
                              decoration: BoxDecoration(
                                color: card.$6,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Icon(card.$1, color: card.$7, size: 20),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Text(card.$2, style: const TextStyle(fontWeight: FontWeight.w700)),
                                  Text(card.$3, style: const TextStyle(color: AppColors.muted, fontSize: 13)),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
              ],
            );
          },
        ),
      ],
    );
  }
}

class _Conversation extends StatelessWidget {
  const _Conversation({
    required this.controller,
    required this.scroll,
    required this.onTrack,
  });

  final IntakeController controller;
  final ScrollController scroll;
  final ValueChanged<String> onTrack;

  @override
  Widget build(BuildContext context) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (scroll.hasClients) {
        scroll.jumpTo(scroll.position.maxScrollExtent);
      }
    });
    return ListView(
      controller: scroll,
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
      children: [
        if (controller.dictating) ...[
          const Icon(Icons.record_voice_over, color: AppColors.indigo, size: 36),
          const SizedBox(height: 8),
          Text(
            controller.t('listeningDictation'),
            textAlign: TextAlign.center,
            style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18),
          ),
          Text(
            controller.t('dictationHelp'),
            textAlign: TextAlign.center,
            style: const TextStyle(color: AppColors.muted),
          ),
          const SizedBox(height: 16),
        ],
        for (final turn in controller.turns) _Bubble(turn: turn, officer: controller.t('officer')),
        if (controller.showConfirmCard)
          Padding(
            padding: const EdgeInsets.only(top: 8, bottom: 8),
            child: ConfirmCard(
              controller: controller,
              onConfirm: controller.confirmDraft,
              onEdit: () => controller.editDetails(),
            ),
          ),
        if (controller.submitted != null)
          ReceiptCard(
            result: controller.submitted!,
            submittedLabel: controller.t('submitted'),
            routedLabel: controller.t('routed'),
            receiptLabel: controller.t('receiptId'),
            copiedLabel: controller.t('copied'),
            trackLabel: controller.t('trackStatus'),
            anotherLabel: controller.t('fileAnother'),
            onTrack: () => onTrack(controller.submitted!.grievanceId),
            onAnother: controller.resetSession,
          ),
        if (controller.errorBanner != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(
              children: [
                Expanded(
                  child: Text(controller.errorBanner!, style: const TextStyle(color: AppColors.rose)),
                ),
                if (controller.retryable)
                  TextButton(
                    key: const Key('retry-chip'),
                    onPressed: controller.retryLast,
                    child: Text(controller.t('retry')),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.turn, required this.officer});
  final ChatTurn turn;
  final String officer;

  @override
  Widget build(BuildContext context) {
    if (turn.pending) {
      return Align(
        alignment: Alignment.centerLeft,
        child: Container(
          margin: const EdgeInsets.only(bottom: 10),
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: AppColors.border),
          ),
          child: const SizedBox(
            width: 18,
            height: 18,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
        ),
      );
    }
    final mine = turn.fromUser;
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        constraints: const BoxConstraints(maxWidth: 560),
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: mine ? AppColors.indigoSoft : AppColors.surface,
          borderRadius: BorderRadius.circular(16),
          border: mine ? null : Border.all(color: AppColors.border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (!mine)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  children: [
                    const BrandMark(size: 22),
                    const SizedBox(width: 6),
                    Text(officer, style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                    if (turn.languageBadge != null) ...[
                      const SizedBox(width: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: AppColors.indigoSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          turn.languageBadge!,
                          style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            Text(turn.text, style: const TextStyle(height: 1.4)),
          ],
        ),
      ),
    );
  }
}

class _ComposerBar extends StatelessWidget {
  const _ComposerBar({
    required this.controller,
    required this.textController,
    required this.focusNode,
  });

  final IntakeController controller;
  final TextEditingController textController;
  final FocusNode focusNode;

  @override
  Widget build(BuildContext context) {
    final dictating = controller.dictating;
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (controller.micBanner != null)
              Container(
                width: double.infinity,
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.amberSoft,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(controller.micBanner!, style: const TextStyle(color: AppColors.amber)),
              ),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
                    decoration: BoxDecoration(
                      color: AppColors.surface,
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(
                        color: dictating ? AppColors.indigo : AppColors.border,
                        width: dictating ? 2 : 1,
                      ),
                    ),
                    child: Column(
                      children: [
                        TextField(
                          key: const Key('composer-field'),
                          controller: textController,
                          focusNode: focusNode,
                          minLines: 1,
                          maxLines: 5,
                          onChanged: controller.setComposer,
                          decoration: InputDecoration(
                            hintText: controller.turns.isEmpty
                                ? controller.t('composerHint')
                                : controller.t('replyHint'),
                            border: InputBorder.none,
                          ),
                        ),
                        if (dictating)
                          Container(
                            key: const Key('dictation-strip'),
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                            decoration: BoxDecoration(
                              color: AppColors.indigoSoft,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Wrap(
                              crossAxisAlignment: WrapCrossAlignment.center,
                              spacing: 6,
                              children: [
                                const Icon(Icons.circle, color: AppColors.rose, size: 10),
                                _MiniWave(level: controller.audioLevel),
                                Text(_fmt(controller.dictationElapsed)),
                                TextButton(
                                  key: const Key('stop-dictating'),
                                  onPressed: controller.stopDictation,
                                  child: Text(controller.t('stopDictating')),
                                ),
                                IconButton(
                                  key: const Key('cancel-dictation'),
                                  onPressed: controller.cancelDictation,
                                  icon: const Icon(Icons.close),
                                ),
                              ],
                            ),
                          ),
                        if (controller.dictationReview)
                          Align(
                            alignment: Alignment.centerLeft,
                            child: Text(
                              '${controller.detectedSpeechLang.toUpperCase()} ${controller.t('detected')} • ${controller.t('editable')}',
                              style: const TextStyle(color: AppColors.indigoDeep, fontSize: 12),
                            ),
                          ),
                        Row(
                          children: [
                            IconButton(
                              key: const Key('mic-button'),
                              tooltip: dictating ? controller.t('stopDictating') : controller.t('dictate'),
                              onPressed: dictating ? controller.stopDictation : controller.startDictation,
                              icon: Icon(dictating ? Icons.mic : Icons.mic_none, color: AppColors.indigo),
                            ),
                            const Spacer(),
                            IconButton.filled(
                              key: const Key('send-button'),
                              tooltip: controller.t('send'),
                              onPressed: (controller.canSend || textController.text.trim().isNotEmpty) &&
                                      !controller.busy
                                  ? () {
                                      controller.setComposer(textController.text);
                                      controller.sendComposer();
                                    }
                                  : null,
                              style: IconButton.styleFrom(
                                backgroundColor: (controller.canSend ||
                                        textController.text.trim().isNotEmpty)
                                    ? AppColors.indigo
                                    : const Color(0xFFE2E8F0),
                                foregroundColor: Colors.white,
                                minimumSize: const Size(48, 48),
                              ),
                              icon: const Icon(Icons.arrow_upward),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                SizedBox(
                  height: 72,
                  child: FilledButton(
                    key: const Key('live-button'),
                    onPressed: controller.startLive,
                    style: FilledButton.styleFrom(
                      backgroundColor: AppColors.indigoDeep,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Icon(Icons.graphic_eq),
                        Text(controller.t('live')),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            if (dictating || controller.dictationReview)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  controller.t('reviewThenSend'),
                  style: const TextStyle(color: AppColors.muted, fontSize: 12),
                ),
              ),
          ],
        ),
      ),
    );
  }

  String _fmt(Duration d) {
    final m = d.inMinutes;
    final s = d.inSeconds % 60;
    return '$m:${s.toString().padLeft(2, '0')}';
  }
}

class _MiniWave extends StatelessWidget {
  const _MiniWave({required this.level});
  final double level;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: List.generate(5, (i) {
        final h = 6.0 + ((i % 3) + 1) * 4 * (0.4 + level);
        return Container(
          width: 3,
          height: h.clamp(6, 18),
          margin: const EdgeInsets.symmetric(horizontal: 1),
          decoration: BoxDecoration(
            color: AppColors.indigo,
            borderRadius: BorderRadius.circular(99),
          ),
        );
      }),
    );
  }
}
