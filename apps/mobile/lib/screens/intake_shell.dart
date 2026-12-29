import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/brand.dart' show LanguagePills;
import '../widgets/confirm_card.dart';
import '../widgets/draft_correction_sheet.dart';
import '../widgets/location_details_form.dart';
import '../widgets/landing/citizen_intro.dart';
import '../widgets/receipt_card.dart';
import 'track_page.dart';
import 'citizen_account_page.dart';
import 'citizen_landing_page.dart';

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
  bool _entered = false;
  bool _aboutOpen = false;

  void _openAbout() => setState(() => _aboutOpen = true);

  void _closeAbout() {
    if (!_aboutOpen) return;
    setState(() => _aboutOpen = false);
  }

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
    // The landing chooser stays on web. The phone app opens the complaint chat.
    if (kIsWeb &&
        !_entered &&
        c.accountApi != null &&
        c.tab == 0 &&
        !c.isSignedIn) {
      return CitizenLandingPage(
        controller: c,
        onSignIn: () {
          setState(() => _entered = true);
          c.selectTab(2);
        },
        onAnonymous: () {
          c.setAnonymousReport(true);
          setState(() => _entered = true);
        },
        onTrack: () {
          setState(() => _entered = true);
          c.openTracking();
        },
      );
    }
    return Scaffold(
      backgroundColor: AppColors.canvas,
      drawer: Drawer(
        width: 300,
        child: SafeArea(child: _Sidebar(controller: c, onAbout: _openAbout)),
      ),
      bottomNavigationBar: _CitizenNav(
        controller: c,
        onNavigate: _closeAbout,
      ),
      body: _aboutOpen
          ? CitizenLandingPage(
              controller: c,
              onBack: _closeAbout,
              onSignIn: () {
                _closeAbout();
                setState(() => _entered = true);
                c.selectTab(2);
              },
              onAnonymous: () {
                c.setAnonymousReport(true);
                _closeAbout();
                setState(() => _entered = true);
                c.selectTab(0);
              },
              onTrack: () {
                _closeAbout();
                setState(() => _entered = true);
                c.openTracking();
              },
            )
          : Row(
              children: [
                Expanded(
                  child: c.tab == 2
                      ? CitizenAccountPage(
                          controller: c,
                          onAbout: _openAbout,
                          onAnonymous: () {
                            c.setAnonymousReport(true);
                            setState(() => _entered = true);
                            c.selectTab(0);
                          },
                        )
                      : c.tab == 1
                          ? TrackPage(controller: c, query: c.trackQuery)
                          : Column(
                              children: [
                                _TopBar(
                                  controller: c,
                                  showMenu: true,
                                ),
                                Expanded(
                                  child: Align(
                                    alignment: Alignment.topCenter,
                                    child: ConstrainedBox(
                                      constraints: const BoxConstraints(
                                          maxWidth: AppTheme.chatMaxWidth),
                                      child: c.showWelcome
                                          ? _Welcome(controller: c)
                                          : _Conversation(
                                              controller: c,
                                              scroll: _scroll,
                                              onTrack: c.openTracking,
                                              onManualLocation:
                                                  c.focusManualLocation,
                                            ),
                                    ),
                                  ),
                                ),
                                Align(
                                  alignment: Alignment.bottomCenter,
                                  child: ConstrainedBox(
                                    constraints: const BoxConstraints(
                                        maxWidth: AppTheme.chatMaxWidth),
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
    required this.showMenu,
  });

  final IntakeController controller;
  final bool showMenu;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(8, 8, 10, 10),
      decoration: const BoxDecoration(
        color: AppColors.surface,
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      child: SafeArea(
        bottom: false,
        child: Row(
          children: [
            if (showMenu)
              IconButton(
                key: const Key('open-navigation'),
                tooltip: MaterialLocalizations.of(context).openAppDrawerTooltip,
                onPressed: () => Scaffold.of(context).openDrawer(),
                icon: const Icon(Icons.menu_rounded),
              ),
            Image.asset('assets/nwcmc-emblem.png',
                width: 28,
                height: 36,
                semanticLabel: 'Nanded City Municipal Corporation'),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    municipalName(controller.languageCode),
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontWeight: FontWeight.w700, fontSize: 15, height: 1.1),
                  ),
                  Text(
                    municipalSubtitle(controller.languageCode),
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        color: AppColors.muted, fontSize: 11, height: 1.2),
                  ),
                ],
              ),
            ),
            LanguagePills(
                value: controller.languageCode,
                onChanged: controller.setLanguage),
          ],
        ),
      ),
    );
  }
}

class _Sidebar extends StatelessWidget {
  const _Sidebar({required this.controller, required this.onAbout});
  final IntakeController controller;
  final VoidCallback onAbout;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 300,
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
              Image.asset('assets/nwcmc-emblem.png', width: 32, height: 42),
              const SizedBox(width: 8),
              Expanded(
                child: Text(municipalName(controller.languageCode),
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
              IconButton(
                tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                onPressed: () => Navigator.of(context).pop(),
                icon: const Icon(Icons.close),
              ),
            ],
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const Key('new-grievance'),
            onPressed: () {
              Navigator.of(context).pop();
              controller.selectTab(0);
              controller.resetSession();
            },
            icon: const Icon(Icons.add),
            label: Text(controller.t('newGrievance')),
            style: FilledButton.styleFrom(
              backgroundColor: AppColors.indigo,
              minimumSize: const Size.fromHeight(48),
            ),
          ),
          const SizedBox(height: 8),
          Material(
            color: Colors.transparent,
            child: InkWell(
              key: const Key('sidebar-about'),
              borderRadius: BorderRadius.circular(12),
              onTap: () {
                Navigator.of(context).pop();
                onAbout();
              },
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 12),
                child: Row(
                  children: [
                    const Icon(Icons.info_outline, color: AppColors.indigoDeep),
                    const SizedBox(width: 12),
                    Text(controller.t('about'),
                        style: const TextStyle(
                            fontWeight: FontWeight.w600, color: AppColors.ink)),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Text(controller.t('quickTrack'),
              style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          const SizedBox(height: 6),
          TextField(
            key: const Key('sidebar-track'),
            decoration: InputDecoration(
              hintText: controller.t('enterGrv'),
              prefixIcon: const Icon(Icons.search),
              border:
                  OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
            onSubmitted: (value) {
              Navigator.of(context).pop();
              controller.openTracking(value);
            },
          ),
          const SizedBox(height: 18),
          Text(controller.t('recent'),
              style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          const SizedBox(height: 8),
          Expanded(
            child: controller.recentReceipts.isEmpty
                ? Text(controller.t('noReceipts'),
                    style: const TextStyle(color: AppColors.muted))
                : ListView(
                    children: [
                      for (final r in controller.recentReceipts)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text('#${r.grievanceId}'),
                          subtitle: Text(r.categoryLabel ?? r.status),
                          trailing: Icon(
                            r.privacyMode == 'MASKED_RELAY'
                                ? Icons.shield
                                : Icons.circle,
                            size: 12,
                            color: r.privacyMode == 'MASKED_RELAY'
                                ? AppColors.shield
                                : AppColors.emerald,
                          ),
                          onTap: () {
                            Navigator.of(context).pop();
                            controller.openTracking(r.grievanceId);
                          },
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
      (
        Icons.water_drop_outlined,
        controller.t('waterTitle'),
        controller.t('waterBody'),
        'There is a water pipeline leak in my area. ',
        false,
        const Color(0xFFE7F3F1),
        const Color(0xFF1F6F66)
      ),
      (
        Icons.lightbulb_outline,
        controller.t('roadTitle'),
        controller.t('roadBody'),
        'The streetlight is not working and the road is damaged near ',
        false,
        const Color(0xFFF8F1DE),
        const Color(0xFF8A6412)
      ),
      (
        Icons.cleaning_services_outlined,
        controller.t('drainTitle'),
        controller.t('drainBody'),
        'The drain is blocked and garbage is not being picked up near ',
        false,
        const Color(0xFFEEF2EA),
        AppColors.indigoDeep
      ),
      (
        Icons.shield_outlined,
        controller.t('safetyTitle'),
        controller.t('safetyBody'),
        'I need to file a confidential safety report. ',
        true,
        AppColors.shield,
        Colors.white
      ),
    ];
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: const BoxDecoration(
                color: AppColors.shield,
                shape: BoxShape.circle,
              ),
              child: const Icon(Icons.auto_awesome,
                  color: Color(0xFFF3CB76), size: 18),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Container(
                padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(6),
                    topRight: Radius.circular(18),
                    bottomLeft: Radius.circular(18),
                    bottomRight: Radius.circular(18),
                  ),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      controller.t('assistantName'),
                      style: const TextStyle(
                        color: AppColors.indigo,
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      controller.t('assistantHello'),
                      style: const TextStyle(height: 1.4, fontSize: 15),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 18),
        Text(
          controller.t('serviceHeading'),
          style: const TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w700,
            color: AppColors.muted,
          ),
        ),
        const SizedBox(height: 10),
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
                      onTap: controller.busy
                          ? null
                          : () =>
                              controller.startTopic(card.$4, privacy: card.$5),
                      borderRadius: BorderRadius.circular(14),
                      child: Container(
                        constraints: const BoxConstraints(minHeight: 68),
                        padding: const EdgeInsets.fromLTRB(12, 12, 10, 12),
                        decoration: BoxDecoration(
                          color: AppColors.surface,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 42,
                              height: 42,
                              decoration: BoxDecoration(
                                color: card.$6,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Icon(card.$1, color: card.$7, size: 21),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Text(card.$2,
                                      style: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                          fontSize: 15)),
                                  const SizedBox(height: 2),
                                  Text(card.$3,
                                      style: const TextStyle(
                                          color: AppColors.muted,
                                          fontSize: 13,
                                          height: 1.3)),
                                ],
                              ),
                            ),
                            const Icon(Icons.chevron_right_rounded,
                                color: AppColors.muted),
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
    required this.onManualLocation,
  });

  final IntakeController controller;
  final ScrollController scroll;
  final ValueChanged<String> onTrack;
  final VoidCallback onManualLocation;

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
        if (controller.agentSpeaking) ...[
          Text(
            controller.speakingLabel,
            textAlign: TextAlign.center,
            style: const TextStyle(
                color: AppColors.indigo, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 12),
        ],
        if (controller.voiceSession) ...[
          const SizedBox(height: 8),
          Center(
            child: _VoiceOrb(
              level: controller.dictating ? controller.audioLevel : 0.18,
              speaking: controller.agentSpeaking,
            ),
          ),
          const SizedBox(height: 16),
          Text(
            controller.agentSpeaking
                ? controller.speakingLabel
                : controller.openingMic
                    ? controller.t('openingMic')
                    : controller.hearing
                        ? controller.t('agentHearing')
                        : controller.t('voiceSpeakNow'),
            textAlign: TextAlign.center,
            style: const TextStyle(
                fontWeight: FontWeight.w700,
                fontSize: 18,
                color: AppColors.ink),
          ),
          if (controller.composerText.trim().isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              controller.composerText,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.muted, height: 1.35),
            ),
          ],
          const SizedBox(height: 16),
        ] else if (controller.dictating) ...[
          const Icon(Icons.record_voice_over,
              color: AppColors.indigo, size: 36),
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
        for (final turn in controller.turns) ...[
          _Bubble(
            turn: turn,
            officer: controller.t('officer'),
            stageLabel: controller.t(switch (controller.replyStage) {
              'checking' => 'stageChecking',
              'preparing' => 'stagePreparing',
              _ => 'stageReading',
            }),
          ),
          if (turn.fromUser)
            for (final id in _mentionedCases(turn.text))
              Align(
                alignment: Alignment.centerRight,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: FilledButton.icon(
                    key: Key('open-$id'),
                    onPressed: () => onTrack(id),
                    icon: const Icon(Icons.timeline, size: 18),
                    label: Text('${controller.t('viewStatus')} #$id'),
                  ),
                ),
              ),
        ],
        if (controller.session?.wantsLocation == true &&
            controller.submitted == null)
          _LocationActionCard(
              controller: controller, onManual: onManualLocation),
        if (controller.session?.wantsImages == true &&
            controller.submitted == null)
          _ImageActionCard(controller: controller),
        if (controller.showConfirmCard)
          Padding(
            padding: const EdgeInsets.only(top: 8, bottom: 8),
            child: ConfirmCard(
              controller: controller,
              onConfirm: controller.confirmDraft,
              onEdit: () async {
                final correction = await showModalBottomSheet<String>(
                  context: context,
                  isScrollControlled: true,
                  showDragHandle: true,
                  builder: (_) => DraftCorrectionSheet(controller: controller),
                );
                if (correction != null) {
                  await controller.editDetails(correction);
                }
              },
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
                  child: Text(controller.errorBanner!,
                      style: const TextStyle(color: AppColors.rose)),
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

Set<String> _mentionedCases(String text) =>
    RegExp(r'GRV[-\s]?(\d{4})[-\s]?(\d{6})', caseSensitive: false)
        .allMatches(text)
        .map((m) => 'GRV-${m[1]}-${m[2]}')
        .toSet();

class _Bubble extends StatelessWidget {
  const _Bubble({
    required this.turn,
    required this.officer,
    this.stageLabel,
  });
  final ChatTurn turn;
  final String officer;
  final String? stageLabel;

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
          child: turn.text.trim().isEmpty
              ? Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 8,
                  children: [
                    const _TypingDots(),
                    if ((stageLabel ?? '').isNotEmpty) Text(stageLabel!),
                  ],
                )
              : Text(turn.text),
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
                    const Icon(Icons.support_agent_rounded,
                        size: 22, color: AppColors.indigoDeep),
                    const SizedBox(width: 6),
                    Text(officer,
                        style: const TextStyle(
                            fontSize: 12, color: AppColors.muted)),
                    if (turn.languageBadge != null) ...[
                      const SizedBox(width: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: AppColors.indigoSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          turn.languageBadge!,
                          style: const TextStyle(
                              fontSize: 10, fontWeight: FontWeight.w700),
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

class _LocationActionCard extends StatelessWidget {
  const _LocationActionCard({required this.controller, required this.onManual});
  final IntakeController controller;
  final VoidCallback onManual;

  @override
  Widget build(BuildContext context) {
    final locating = controller.locating;
    final session = controller.session;
    final canReviewUnknown =
        (session?.draftCard.broadLocationTaluka ?? '').trim().isNotEmpty &&
            session?.missingExactPlace == true;
    return Container(
      key: const Key('location-action-card'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.place_outlined,
                  color: AppColors.indigo, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  controller.t('incidentLocation'),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton.icon(
                key: const Key('share-location'),
                onPressed:
                    controller.busy ? null : controller.shareCurrentLocation,
                style: FilledButton.styleFrom(
                  backgroundColor: AppColors.indigo,
                  foregroundColor: Colors.white,
                ),
                icon: locating
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.my_location, size: 18),
                label: Text(
                  locating
                      ? controller.t('locating')
                      : controller.t('shareLocation'),
                ),
              ),
              if (session?.allowsManualLocation != false)
                OutlinedButton(
                  key: const Key('enter-manually'),
                  onPressed: locating || controller.busy ? null : onManual,
                  child: Text(controller.t('enterManually')),
                ),
              if (canReviewUnknown)
                TextButton(
                  key: const Key('unknown-exact-location'),
                  onPressed:
                      controller.busy ? null : controller.requestLocationReview,
                  child: Text(controller.t('unknownExactLocation')),
                ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            controller.t('locationSuggestHint'),
            style: const TextStyle(color: AppColors.muted, fontSize: 12),
          ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              key: const Key('location-terms'),
              onPressed: () => showDialog<void>(
                context: context,
                builder: (context) => AlertDialog(
                  title: Text(controller.t('locationTerms')),
                  content: SingleChildScrollView(
                    child: Text(controller.t('locationTermsBody')),
                  ),
                  actions: [
                    TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(controller.t('close')),
                    ),
                  ],
                ),
              ),
              child: Text(controller.t('locationTerms')),
            ),
          ),
          if (controller.showLocationDetails)
            LocationDetailsForm(
              key: ValueKey(
                '${session?.draftId}:${session?.draftCard.broadLocationTaluka ?? ''}:${session?.googleAddressSuggestion ?? ''}',
              ),
              controller: controller,
            ),
        ],
      ),
    );
  }
}

class _ImageActionCard extends StatelessWidget {
  const _ImageActionCard({required this.controller});
  final IntakeController controller;

  @override
  Widget build(BuildContext context) {
    final attachments = controller.session?.attachments ?? const [];
    final count = attachments.length;
    final canAddMore = count < 3;
    return Container(
      key: const Key('image-action-card'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.photo_library_outlined,
                  size: 18, color: AppColors.indigo),
              const SizedBox(width: 6),
              Text(
                '${controller.t('photosCount')} ($count/3)',
                style:
                    const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
              ),
              if (controller.uploadingPhotos &&
                  controller.uploadProgressText != null) ...[
                const SizedBox(width: 10),
                const SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(
                    controller.uploadProgressText!,
                    overflow: TextOverflow.ellipsis,
                    style:
                        const TextStyle(color: AppColors.muted, fontSize: 12),
                  ),
                ),
              ],
            ],
          ),
          if (attachments.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                for (final item in attachments)
                  Stack(
                    clipBehavior: Clip.none,
                    children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(8),
                        child: Image.network(
                          controller.previewUrl(item),
                          width: 72,
                          height: 72,
                          fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => Container(
                            width: 72,
                            height: 72,
                            color: const Color(0xFFF1F5F9),
                            child: const Icon(Icons.image_outlined),
                          ),
                        ),
                      ),
                      Positioned(
                        top: -6,
                        right: -6,
                        child: InkWell(
                          key: Key('remove-photo-${item.id}'),
                          onTap: controller.busy
                              ? null
                              : () => controller.removeAttachment(item.id),
                          borderRadius: BorderRadius.circular(999),
                          child: Container(
                            padding: const EdgeInsets.all(3),
                            decoration: const BoxDecoration(
                              color: AppColors.rose,
                              shape: BoxShape.circle,
                            ),
                            child: const Icon(Icons.close,
                                size: 14, color: Colors.white),
                          ),
                        ),
                      ),
                    ],
                  ),
              ],
            ),
          ],
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (canAddMore)
                FilledButton.icon(
                  key: const Key('attach-photo'),
                  onPressed:
                      controller.busy ? null : () => controller.attachPhotos(),
                  style: FilledButton.styleFrom(
                    backgroundColor:
                        count == 0 ? AppColors.indigo : AppColors.indigoSoft,
                    foregroundColor:
                        count == 0 ? Colors.white : AppColors.indigoDeep,
                  ),
                  icon:
                      const Icon(Icons.add_photo_alternate_outlined, size: 18),
                  label: Text(
                    count == 0
                        ? controller.t('attachPhoto')
                        : controller.t('addMorePhotos'),
                  ),
                ),
              if (canAddMore && !kIsWeb)
                OutlinedButton.icon(
                  key: const Key('take-photo'),
                  onPressed: controller.busy
                      ? null
                      : () => controller.attachPhotos(camera: true),
                  icon: const Icon(Icons.photo_camera_outlined, size: 18),
                  label: Text(controller.t('takePhoto')),
                ),
              if (count > 0)
                FilledButton.icon(
                  key: const Key('continue-review'),
                  onPressed: controller.busy ? null : controller.finishPhotos,
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.emerald,
                    foregroundColor: Colors.white,
                  ),
                  icon: const Icon(Icons.check_circle_outline, size: 18),
                  label: Text(controller.t('continueReview')),
                )
              else
                OutlinedButton(
                  key: const Key('skip-photo'),
                  onPressed: controller.busy ? null : controller.skipPhotos,
                  child: Text(controller.t('skipPhoto')),
                ),
            ],
          ),
        ],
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
    final opening = controller.openingMic;
    final finishing = controller.finishingDictation;
    final canSend = !opening &&
        !dictating &&
        !finishing &&
        !controller.busy &&
        !controller.agentSpeaking &&
        textController.text.trim().isNotEmpty;
    return SafeArea(
      top: false,
      child: Container(
        decoration: const BoxDecoration(
          color: AppColors.surface,
          border: Border(top: BorderSide(color: AppColors.border)),
        ),
        padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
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
                child: Text(controller.micBanner!,
                    style: const TextStyle(color: AppColors.amber)),
              ),
            if (controller.errorBanner != null)
              Container(
                key: const Key('photo-error-banner'),
                width: double.infinity,
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppColors.roseSoft,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  controller.errorBanner!,
                  style: const TextStyle(
                    color: AppColors.rose,
                    fontSize: 14,
                    height: 1.35,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            if (controller.statusBanner != null)
              Container(
                key: const Key('status-banner'),
                width: double.infinity,
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.amberSoft,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  controller.statusBanner!,
                  style: const TextStyle(color: AppColors.amber, fontSize: 13),
                ),
              ),
            Container(
              padding: const EdgeInsets.fromLTRB(12, 4, 6, 6),
              decoration: BoxDecoration(
                color: AppColors.canvas,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                  color: dictating ? AppColors.indigo : AppColors.border,
                  width: dictating ? 1.5 : 1,
                ),
              ),
              child: Column(
                children: [
                  if (!controller.voiceSession)
                    TextField(
                      key: const Key('composer-field'),
                      controller: textController,
                      focusNode: focusNode,
                      minLines: 1,
                      maxLines: 5,
                      readOnly: opening || dictating || finishing,
                      onChanged: controller.setComposer,
                      decoration: InputDecoration(
                        hintText: controller.turns.isEmpty
                            ? controller.t('composerHint')
                            : controller.t('replyHint'),
                        filled: false,
                        border: InputBorder.none,
                        enabledBorder: InputBorder.none,
                        focusedBorder: InputBorder.none,
                      ),
                    ),
                  if (!controller.voiceSession &&
                      controller.dictationReview &&
                      controller.detectedSpeechLang != null)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        '${controller.detectedSpeechLang!.toUpperCase()} ${controller.t('detected')} • ${controller.t('editable')}',
                        style: const TextStyle(
                            color: AppColors.indigoDeep, fontSize: 12),
                      ),
                    ),
                  Row(
                    children: [
                      IconButton(
                        key: const Key('mic-button'),
                        tooltip: controller.voiceSession
                            ? controller.t('endVoice')
                            : controller.t('dictate'),
                        onPressed:
                            (controller.busy || controller.agentSpeaking) &&
                                    !controller.voiceSession
                                ? null
                                : controller.toggleVoiceChat,
                        style: IconButton.styleFrom(
                          backgroundColor: controller.voiceSession
                              ? AppColors.indigo
                              : Colors.transparent,
                          foregroundColor: controller.voiceSession
                              ? Colors.white
                              : AppColors.indigo,
                        ),
                        icon: Icon(controller.voiceSession
                            ? Icons.pause_rounded
                            : Icons.mic_none),
                      ),
                      if (controller.voiceSession || opening || dictating) ...[
                        const SizedBox(width: 8),
                        if (dictating)
                          _ListeningWave(
                            key: const Key('dictation-strip'),
                            level: controller.audioLevel,
                            label: controller.hearing
                                ? controller.t('agentHearing')
                                : controller.t('voiceSpeakNow'),
                          )
                        else if (controller.agentSpeaking || opening)
                          Expanded(
                            child: Row(
                              key: const Key('dictation-strip'),
                              children: [
                                if (controller.agentSpeaking)
                                  const _SpeakingWave()
                                else
                                  const _TypingDots(),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    controller.agentSpeaking
                                        ? controller.speakingLabel
                                        : controller.t('openingMic'),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                        fontSize: 14,
                                        fontWeight: FontWeight.w600,
                                        color: AppColors.indigoDeep),
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ] else ...[
                        IconButton(
                          key: const Key('composer-attach'),
                          tooltip: controller.t('attachPhoto'),
                          onPressed: controller.busy ||
                                  controller.draftId == null ||
                                  controller.submitted != null ||
                                  controller.session?.isConversationalOnly ==
                                      true ||
                                  (controller.session?.attachments.length ??
                                          0) >=
                                      3
                              ? null
                              : () => controller.attachPhotos(),
                          icon: const Icon(Icons.add_a_photo_outlined,
                              color: AppColors.indigo),
                        ),
                        const Spacer(),
                        IconButton.filled(
                          key: const Key('send-button'),
                          tooltip: controller.t('send'),
                          onPressed: canSend
                              ? () {
                                  controller.setComposer(textController.text);
                                  controller.sendComposer();
                                }
                              : null,
                          style: IconButton.styleFrom(
                            backgroundColor: canSend
                                ? AppColors.indigo
                                : const Color(0xFFE2E8F0),
                            foregroundColor: Colors.white,
                            minimumSize: const Size(48, 48),
                          ),
                          icon: const Icon(Icons.arrow_upward_rounded),
                        ),
                      ],
                    ],
                  ),
                ],
              ),
            ),
            if (!controller.voiceSession && (dictating || finishing))
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  controller.t('dictationHelp'),
                  style: const TextStyle(color: AppColors.muted, fontSize: 12),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _CitizenNav extends StatelessWidget {
  const _CitizenNav({required this.controller, this.onNavigate});
  final IntakeController controller;
  final VoidCallback? onNavigate;

  @override
  Widget build(BuildContext context) {
    final items = <({
      Key key,
      IconData icon,
      IconData selectedIcon,
      String label,
      int tab
    })>[
      (
        key: const Key('tab-complaint'),
        icon: Icons.auto_awesome_outlined,
        selectedIcon: Icons.auto_awesome,
        label: controller.t('tabComplaint'),
        tab: 0,
      ),
      (
        key: const Key('tab-track'),
        icon: Icons.route_outlined,
        selectedIcon: Icons.route,
        label: controller.t('tabTrack'),
        tab: 1,
      ),
      if (controller.accountApi != null)
        (
          key: const Key('tab-account'),
          icon: controller.isSignedIn
              ? Icons.folder_open_outlined
              : Icons.person_outline,
          selectedIcon:
              controller.isSignedIn ? Icons.folder_open : Icons.person,
          label: controller.t(controller.isSignedIn ? 'myCases' : 'signIn'),
          tab: 2,
        ),
    ];
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    return ColoredBox(
      color: AppColors.canvas,
      child: Padding(
        padding: EdgeInsets.fromLTRB(18, 4, 18, bottomInset > 0 ? 18 : 10),
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: BorderRadius.circular(26),
            border: Border.all(color: const Color(0xFFE4E9E1)),
            boxShadow: const [
              BoxShadow(
                color: Color(0x120F241C),
                blurRadius: 28,
                offset: Offset(0, 10),
              ),
            ],
          ),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(6, 8, 6, 8),
            child: Row(
              children: [
                for (final item in items)
                  Expanded(
                    child: _NavItem(
                      key: item.key,
                      icon: controller.tab == item.tab
                          ? item.selectedIcon
                          : item.icon,
                      label: item.label,
                      selected: controller.tab == item.tab,
                      onTap: () {
                        onNavigate?.call();
                        controller.selectTab(item.tab);
                      },
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NavItem extends StatelessWidget {
  const _NavItem({
    super.key,
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? AppColors.indigoDeep : AppColors.muted;
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(18),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 2, horizontal: 4),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                AnimatedContainer(
                  duration: const Duration(milliseconds: 180),
                  curve: Curves.easeOutCubic,
                  width: selected ? 56 : 40,
                  height: 32,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: selected ? AppColors.indigoSoft : Colors.transparent,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Icon(icon, size: 22, color: color),
                ),
                const SizedBox(height: 4),
                AnimatedDefaultTextStyle(
                  duration: const Duration(milliseconds: 180),
                  curve: Curves.easeOutCubic,
                  style: TextStyle(
                    fontSize: 11,
                    height: 1.1,
                    fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                    color: color,
                  ),
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textAlign: TextAlign.center,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ListeningWave extends StatefulWidget {
  const _ListeningWave({super.key, required this.level, required this.label});

  final double level;
  final String label;

  @override
  State<_ListeningWave> createState() => _ListeningWaveState();
}

class _ListeningWaveState extends State<_ListeningWave>
    with SingleTickerProviderStateMixin {
  late final AnimationController _motion = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1100),
  )..repeat();

  @override
  void dispose() {
    _motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return Expanded(
      child: Row(
        children: [
          SizedBox(
            height: 28,
            child: AnimatedBuilder(
              animation: _motion,
              builder: (context, _) {
                final voice = widget.level.clamp(0.0, 1.0);
                final energy = voice < 0.08 ? 0.34 : 0.42 + voice * 0.58;
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    for (var i = 0; i < 9; i++) ...[
                      _bar(i, energy, reduceMotion),
                      if (i != 8) const SizedBox(width: 3),
                    ],
                  ],
                );
              },
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              widget.label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: AppColors.indigo,
                fontSize: 14,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _bar(int index, double energy, bool reduceMotion) {
    final wave = reduceMotion
        ? 0.55
        : 0.5 + 0.5 * math.sin((_motion.value * math.pi * 2) + index * 0.72);
    final height = 6.0 + 20.0 * energy * (0.35 + 0.65 * wave);
    return Container(
      width: 3.5,
      height: height,
      decoration: BoxDecoration(
        color: AppColors.indigo.withValues(alpha: 0.45 + 0.55 * energy),
        borderRadius: BorderRadius.circular(4),
      ),
    );
  }
}

class _TypingDots extends StatefulWidget {
  const _TypingDots();

  @override
  State<_TypingDots> createState() => _TypingDotsState();
}

class _TypingDotsState extends State<_TypingDots>
    with SingleTickerProviderStateMixin {
  late final AnimationController _motion = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  )..repeat();

  @override
  void dispose() {
    _motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return SizedBox(
      key: const Key('typing-dots'),
      height: 16,
      child: AnimatedBuilder(
        animation: _motion,
        builder: (context, _) {
          return Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (var i = 0; i < 3; i++) ...[
                _dot(i, reduceMotion),
                if (i != 2) const SizedBox(width: 5),
              ],
            ],
          );
        },
      ),
    );
  }

  Widget _dot(int index, bool reduceMotion) {
    final phase =
        reduceMotion ? 1.0 : _bounce((_motion.value + index * 0.18) % 1);
    return Transform.translate(
      offset: Offset(0, -3.5 * phase),
      child: Opacity(
        opacity: 0.35 + 0.65 * phase,
        child: Container(
          width: 7,
          height: 7,
          decoration: const BoxDecoration(
            color: AppColors.indigo,
            shape: BoxShape.circle,
          ),
        ),
      ),
    );
  }

  double _bounce(double phase) {
    if (phase < 0.45) return Curves.easeOut.transform(phase / 0.45);
    if (phase < 0.9) {
      return 1 - Curves.easeIn.transform((phase - 0.45) / 0.45);
    }
    return 0;
  }
}

class _SpeakingWave extends StatefulWidget {
  const _SpeakingWave();

  @override
  State<_SpeakingWave> createState() => _SpeakingWaveState();
}

class _SpeakingWaveState extends State<_SpeakingWave>
    with SingleTickerProviderStateMixin {
  late final AnimationController _motion = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 700),
  )..repeat();

  @override
  void dispose() {
    _motion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return SizedBox(
      height: 18,
      child: AnimatedBuilder(
        animation: _motion,
        builder: (context, _) {
          return Row(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              for (var i = 0; i < 4; i++) ...[
                Container(
                  width: 3,
                  height: reduceMotion
                      ? 10
                      : 6 +
                          10 *
                              (0.5 +
                                  0.5 *
                                      math.sin((_motion.value * math.pi * 2) +
                                          i * 0.9)),
                  decoration: BoxDecoration(
                    color: AppColors.indigo,
                    borderRadius: BorderRadius.circular(3),
                  ),
                ),
                if (i != 3) const SizedBox(width: 3),
              ],
            ],
          );
        },
      ),
    );
  }
}

class _VoiceOrb extends StatelessWidget {
  const _VoiceOrb({required this.level, required this.speaking});

  final double level;
  final bool speaking;

  @override
  Widget build(BuildContext context) {
    final shown = level.clamp(0.0, 1.0);
    final size = 132.0 + (shown * 18);
    return AnimatedContainer(
      duration: const Duration(milliseconds: 90),
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: const RadialGradient(
          center: Alignment(-0.3, -0.4),
          colors: [
            Color(0xFF7DCFB6),
            AppColors.indigo,
            AppColors.indigoDeep,
          ],
        ),
        boxShadow: [
          BoxShadow(
            color: AppColors.indigo.withValues(alpha: 0.18 + shown * 0.28),
            blurRadius: 22 + shown * 16,
            spreadRadius: 2 + shown * 6,
          ),
        ],
      ),
      child: Icon(
        speaking ? Icons.graphic_eq_rounded : Icons.mic_none_rounded,
        color: Colors.white,
        size: 36,
      ),
    );
  }
}
