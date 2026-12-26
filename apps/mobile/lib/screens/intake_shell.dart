import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/brand.dart';
import '../widgets/confirm_card.dart';
import '../widgets/receipt_card.dart';
import 'track_page.dart';
import 'citizen_account_page.dart';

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
    return Scaffold(
      backgroundColor: AppColors.canvas,
      drawer: Drawer(
        width: 300,
        child: SafeArea(child: _Sidebar(controller: c)),
      ),
      bottomNavigationBar: NavigationBar(
        height: 64,
        backgroundColor: AppColors.surface,
        selectedIndex: c.tab,
        onDestinationSelected: c.selectTab,
        destinations: [
          NavigationDestination(
            key: const Key('tab-complaint'),
            icon: const Icon(Icons.chat_bubble_outline),
            selectedIcon: const Icon(Icons.chat_bubble),
            label: c.t('tabComplaint'),
          ),
          NavigationDestination(
            key: const Key('tab-track'),
            icon: const Icon(Icons.timeline),
            label: c.t('tabTrack'),
          ),
          if (c.accountApi != null)
            NavigationDestination(
                icon: const Icon(Icons.person_outline),
                label: c.t(c.isSignedIn ? 'myCases' : 'signIn')),
        ],
      ),
      body: Row(
        children: [
          Expanded(
            child: c.tab == 2
                ? CitizenAccountPage(controller: c)
                : c.tab == 1
                    ? TrackPage(controller: c, query: c.trackQuery)
                    : Column(
                        children: [
                          _TopBar(
                            controller: c,
                            showMenu: true,
                            onTrack: c.openTracking,
                          ),
                          if (c.accountApi != null &&
                              c.isSignedIn &&
                              c.draftId == null)
                            Padding(
                              padding:
                                  const EdgeInsets.symmetric(horizontal: 20),
                              child: SwitchListTile(
                                title: Text(c.t('anonymousReport')),
                                value: c.isAnonymousReport,
                                onChanged: c.busy ? null : c.setAnonymousReport,
                                contentPadding: EdgeInsets.zero,
                              ),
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
                                        onManualLocation: () =>
                                            _composerFocus.requestFocus(),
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
                key: const Key('open-navigation'),
                tooltip: MaterialLocalizations.of(context).openAppDrawerTooltip,
                onPressed: () => Scaffold.of(context).openDrawer(),
                icon: const Icon(Icons.menu),
              ),
            const BrandMark(),
            const SizedBox(width: 8),
            if (MediaQuery.sizeOf(context).width >= 420)
              Flexible(
                child: Text(
                  controller.t('appTitle'),
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                      fontWeight: FontWeight.w700, fontSize: 16),
                ),
              ),
            const Spacer(),
            LanguagePills(
                value: controller.languageCode,
                onChanged: controller.setLanguage),
            const SizedBox(width: 8),
            OutlinedButton(
              key: const Key('track-button'),
              onPressed: onTrack,
              style: OutlinedButton.styleFrom(
                minimumSize: const Size(0, 48),
                padding: const EdgeInsets.symmetric(horizontal: 8),
                visualDensity: VisualDensity.compact,
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(999)),
              ),
              child: Text(
                MediaQuery.sizeOf(context).width < 420
                    ? 'Track'
                    : controller.t('track'),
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
              const BrandMark(),
              const SizedBox(width: 8),
              const Expanded(
                child: Text('Nivaran-AI',
                    style: TextStyle(fontWeight: FontWeight.w700)),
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
          const SizedBox(height: 16),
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
        Icons.water_drop,
        controller.t('waterTitle'),
        controller.t('waterBody'),
        'There is a water pipeline leak in my area. ',
        false,
        AppColors.indigoSoft,
        AppColors.indigo
      ),
      (
        Icons.lightbulb_outline,
        controller.t('roadTitle'),
        controller.t('roadBody'),
        'The streetlight is not working and the road is damaged near ',
        false,
        AppColors.indigoSoft,
        AppColors.indigo
      ),
      (
        Icons.cleaning_services_outlined,
        controller.t('drainTitle'),
        controller.t('drainBody'),
        'The drain is blocked and garbage is not being picked up near ',
        false,
        AppColors.indigoSoft,
        AppColors.indigo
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
      padding: const EdgeInsets.fromLTRB(20, 28, 20, 20),
      children: [
        if (controller.accountApi != null && !controller.isSignedIn) ...[
          _AccessCard(controller: controller),
          const SizedBox(height: 24),
        ],
        const Center(child: BrandMark(size: 56)),
        const SizedBox(height: 16),
        Text(
          controller.t('hero'),
          textAlign: TextAlign.center,
          style: const TextStyle(
              fontSize: 26, fontWeight: FontWeight.w700, height: 1.2),
        ),
        const SizedBox(height: 8),
        Text(
          controller.t('heroSub'),
          textAlign: TextAlign.center,
          style: const TextStyle(color: AppColors.muted, height: 1.4),
        ),
        const SizedBox(height: 24),

        if (controller.recentReceipts.isNotEmpty) ...[
          Text(controller.t('recent'),
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          for (final receipt in controller.recentReceipts.take(3))
            Card(
              elevation: 0,
              color: AppColors.surface,
              child: ListTile(
                leading: const Icon(Icons.receipt_long_outlined,
                    color: AppColors.indigo),
                title: Text('#${receipt.grievanceId}'),
                subtitle: Text(receipt.categoryLabel ?? receipt.status),
                trailing: const Icon(Icons.arrow_forward_rounded),
                onTap: () => controller.openTracking(receipt.grievanceId),
              ),
            ),
          const SizedBox(height: 24),
        ],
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
                      onTap: () =>
                          controller.prefillPrompt(card.$4, privacy: card.$5),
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
                                  Text(card.$2,
                                      style: const TextStyle(
                                          fontWeight: FontWeight.w700)),
                                  Text(card.$3,
                                      style: const TextStyle(
                                          color: AppColors.muted,
                                          fontSize: 13)),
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

class _AccessCard extends StatefulWidget {
  const _AccessCard({required this.controller});
  final IntakeController controller;

  @override
  State<_AccessCard> createState() => _AccessCardState();
}

class _AccessCardState extends State<_AccessCard> {
  bool _anonymous = false;

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return AnimatedContainer(
      key: const Key('citizen-access-card'),
      duration: Duration(milliseconds: reduceMotion ? 0 : 200),
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppColors.indigoSoft, AppColors.surface],
        ),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: AppColors.indigo.withValues(alpha: .16)),
        boxShadow: [
          BoxShadow(
              color: AppColors.indigo.withValues(alpha: .05),
              blurRadius: 24,
              offset: const Offset(0, 8))
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(children: [
            Icon(_anonymous ? Icons.shield_outlined : Icons.person_outline,
                color: AppColors.indigo),
            const SizedBox(width: 10),
            Expanded(
                child: Text(
                    c.t(_anonymous ? 'filingAnonymously' : 'accessTitle'),
                    style: const TextStyle(
                        fontSize: 18, fontWeight: FontWeight.w700))),
          ]),
          const SizedBox(height: 10),
          Text(c.t(_anonymous ? 'anonymousAccessBody' : 'accessBody'),
              style: const TextStyle(color: AppColors.muted, height: 1.5)),
          const SizedBox(height: 18),
          FilledButton.icon(
            key: const Key('citizen-sign-in'),
            onPressed: () => c.selectTab(2),
            icon: const Icon(Icons.login_rounded),
            label: Text(c.t('signIn')),
            style:
                FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          ),
          if (!_anonymous) ...[
            const SizedBox(height: 10),
            OutlinedButton.icon(
              key: const Key('continue-anonymously'),
              onPressed: () {
                c.setAnonymousReport(true);
                setState(() => _anonymous = true);
              },
              icon: const Icon(Icons.shield_outlined),
              label: Text(c.t('continueAnonymously')),
              style: OutlinedButton.styleFrom(
                  minimumSize: const Size.fromHeight(48)),
            ),
          ],
        ],
      ),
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
        if (controller.dictating) ...[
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
          _Bubble(turn: turn, officer: controller.t('officer')),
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
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          FilledButton.icon(
            key: const Key('share-location'),
            onPressed: controller.busy ? null : controller.shareCurrentLocation,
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
          OutlinedButton(
            key: const Key('enter-manually'),
            onPressed: locating ? null : onManual,
            child: Text(controller.t('enterManually')),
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
        textController.text.trim().isNotEmpty;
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
                child: Text(controller.micBanner!,
                    style: const TextStyle(color: AppColors.amber)),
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
                    // Live words are being written here until Stop is pressed.
                    readOnly: opening || dictating || finishing,
                    onChanged: controller.setComposer,
                    decoration: InputDecoration(
                      hintText: controller.turns.isEmpty
                          ? controller.t('composerHint')
                          : controller.t('replyHint'),
                      border: InputBorder.none,
                    ),
                  ),
                  if (opening || dictating || finishing)
                    Container(
                      key: const Key('dictation-strip'),
                      padding: const EdgeInsets.fromLTRB(12, 8, 4, 8),
                      decoration: BoxDecoration(
                        color: AppColors.indigoSoft,
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Row(
                        children: [
                          if (dictating) ...[
                            const Icon(Icons.circle,
                                color: AppColors.rose, size: 10),
                            const SizedBox(width: 8),
                            _MiniWave(level: controller.audioLevel),
                          ] else
                            const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              dictating
                                  ? '${controller.t('listeningDictation')} · ${_fmt(controller.dictationElapsed)}'
                                  : controller.t(opening
                                      ? 'openingMic'
                                      : 'finishingDictation'),
                              style: const TextStyle(
                                  fontSize: 12, color: AppColors.indigoDeep),
                            ),
                          ),
                          if (dictating)
                            FilledButton.icon(
                              key: const Key('stop-dictating'),
                              onPressed: controller.stopDictation,
                              style: FilledButton.styleFrom(
                                backgroundColor: AppColors.rose,
                                minimumSize: const Size(88, 44),
                              ),
                              icon: const Icon(Icons.stop),
                              label: Text(controller.t('stopDictating')),
                            ),
                          IconButton(
                            key: const Key('cancel-dictation'),
                            tooltip: controller.t('cancelDictation'),
                            onPressed: controller.cancelDictation,
                            icon: const Icon(Icons.close),
                          ),
                        ],
                      ),
                    ),
                  if (controller.dictationReview &&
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
                        tooltip: controller.t('dictate'),
                        onPressed:
                            opening || dictating || finishing || controller.busy
                                ? null
                                : controller.startDictation,
                        icon: Icon(dictating ? Icons.mic : Icons.mic_none,
                            color: AppColors.indigo),
                      ),
                      IconButton(
                        key: const Key('composer-attach'),
                        tooltip: controller.t('attachPhoto'),
                        onPressed: controller.busy ||
                                controller.draftId == null ||
                                controller.submitted != null ||
                                controller.session?.isConversationalOnly ==
                                    true ||
                                (controller.session?.attachments.length ?? 0) >=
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
                        icon: const Icon(Icons.arrow_upward),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            if (dictating || finishing || controller.dictationReview)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  controller.t(dictating ? 'dictationHelp' : 'reviewThenSend'),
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
