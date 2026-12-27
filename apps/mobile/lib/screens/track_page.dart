import 'dart:async';

import 'package:flutter/material.dart';

import '../api/models.dart';
import '../config.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

const _stageIcons = <String, IconData>{
  'submitted': Icons.assignment_turned_in_outlined,
  'assigned': Icons.account_balance_outlined,
  'reopened': Icons.replay,
  'ai_review': Icons.auto_awesome_outlined,
  'officer_review': Icons.person_search_outlined,
  'inspection': Icons.travel_explore,
  'work': Icons.construction,
  'confirmation': Icons.how_to_reg_outlined,
  'closed': Icons.check_circle_outline,
};

/// Full-page status lookup: where a case is now, what happened and when.
class TrackPage extends StatefulWidget {
  const TrackPage({super.key, required this.controller, this.query = ''});

  final IntakeController controller;
  final String query;

  @override
  State<TrackPage> createState() => _TrackPageState();
}

class _TrackPageState extends State<TrackPage> {
  late final TextEditingController _id =
      TextEditingController(text: widget.query);
  final _receipt = TextEditingController();
  Timer? _refresh;

  @override
  void initState() {
    super.initState();
    // Keep an open case current without the citizen having to look it up again.
    _refresh = Timer.periodic(
      const Duration(seconds: 30),
      (_) => widget.controller.refreshTrack(),
    );
  }

  @override
  void didUpdateWidget(TrackPage old) {
    super.didUpdateWidget(old);
    if (old.query != widget.query) _id.text = widget.query;
  }

  @override
  void dispose() {
    _refresh?.cancel();
    _id.dispose();
    _receipt.dispose();
    super.dispose();
  }

  void _lookup(String id) {
    FocusScope.of(context).unfocus();
    _id.text = id;
    widget.controller.lookup(id);
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final result = c.trackResult;
    return SafeArea(
      child: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: AppTheme.chatMaxWidth),
          child: ListView(
            key: const Key('track-page'),
            padding: const EdgeInsets.fromLTRB(16, 20, 16, 32),
            children: [
              Text(c.t('trackTitle'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 22)),
              const SizedBox(height: 4),
              Text(c.t('trackHelp'), style: const TextStyle(color: AppColors.muted)),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      key: const Key('track-field'),
                      controller: _id,
                      textInputAction: TextInputAction.search,
                      onSubmitted: _lookup,
                      decoration: InputDecoration(
                        hintText: 'GRV-${DateTime.now().year}-000123',
                        prefixIcon: const Icon(Icons.search),
                        filled: true,
                        fillColor: AppColors.surface,
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    key: const Key('track-lookup'),
                    onPressed: c.trackBusy ? null : () => _lookup(_id.text),
                    style: FilledButton.styleFrom(minimumSize: const Size(88, 52)),
                    child: Text(c.t('lookup')),
                  ),
                ],
              ),
              if (c.recentReceipts.isNotEmpty) ...[
                const SizedBox(height: 20),
                Text(c.t('recent'),
                    style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                for (final receipt in c.recentReceipts)
                  Card(
                    key: Key('recent-${receipt.grievanceId}'),
                    elevation: 0,
                    color: AppColors.surface,
                    child: ListTile(
                      leading: const Icon(Icons.receipt_long_outlined,
                          color: AppColors.indigo),
                      title: Text('#${receipt.grievanceId}'),
                      subtitle:
                          Text(receipt.categoryLabel ?? receipt.status),
                      trailing: const Icon(Icons.arrow_forward_rounded),
                      onTap: () => _lookup(receipt.grievanceId),
                    ),
                  ),
              ],
              const SizedBox(height: 16),
              if (c.trackBusy && result == null) const LinearProgressIndicator(),
              if (c.trackError != null)
                Container(
                  key: const Key('track-error'),
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppColors.roseSoft,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(c.trackError!, style: const TextStyle(color: AppColors.rose)),
                ),
              if (result != null)
                _CaseView(controller: c, result: result, receiptController: _receipt),
            ],
          ),
        ),
      ),
    );
  }
}

class _CaseView extends StatelessWidget {
  const _CaseView({
    required this.controller,
    required this.result,
    required this.receiptController,
  });

  final IntakeController controller;
  final GrievanceStatus result;
  final TextEditingController receiptController;

  String t(String key) => controller.t(key);

  String _when(DateTime? at) => at == null ? '' : formatWhen(at, controller.languageCode);

  @override
  Widget build(BuildContext context) {
    return Column(
      key: const Key('track-result'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _summary(),
        if ((result.resolutionText ?? '').trim().isNotEmpty || result.resolutionPhotos.isNotEmpty) ...[
          const SizedBox(height: 12),
          ValueListenableBuilder<TextEditingValue>(
            valueListenable: receiptController,
            builder: (context, value, child) {
              final token = controller.receiptTokenFor(result.grievanceId) ?? value.text.trim();
              final canViewPhotos = token.isNotEmpty || controller.ownedCaseIds.contains(result.grievanceId);
              return _outcome(context, showPhotos: canViewPhotos);
            },
          ),
        ],
        if (result.canFeedback || result.resolutionPhotos.isNotEmpty &&
            controller.receiptTokenFor(result.grievanceId) == null &&
            !controller.ownedCaseIds.contains(result.grievanceId)) ...[
          const SizedBox(height: 12),
          _feedback(),
        ],
        const SizedBox(height: 12),
        _timeline(),
        const SizedBox(height: 12),
        _why(),
        const SizedBox(height: 12),
        _details(),
      ],
    );
  }

  Widget _card({required Widget child, Color? color, Color? border}) => Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: color ?? AppColors.surface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: border ?? AppColors.border),
        ),
        child: child,
      );

  Widget _title(String text) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Text(text, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
      );

  Widget _summary() {
    final stage = result.currentStage;
    final done = stage == 'closed';
    final tone = done ? AppColors.emerald : AppColors.indigo;
    return _card(
      color: done ? AppColors.emeraldSoft : AppColors.indigoSoft,
      border: tone.withValues(alpha: 0.3),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: 24,
            backgroundColor: tone,
            child: Icon(_stageIcons[stage] ?? Icons.hourglass_top, color: Colors.white),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('#${result.grievanceId}',
                    style: const TextStyle(color: AppColors.muted, fontWeight: FontWeight.w600, fontSize: 13)),
                const SizedBox(height: 2),
                Text(
                  stage == null ? result.status : t('stage_$stage'),
                  key: const Key('track-current-stage'),
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 20, color: tone),
                ),
                if (stage != null) ...[
                  const SizedBox(height: 4),
                  Text(t('stageHint_$stage')),
                ],
                if (result.expectedBy != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    '${t(result.expectedBy!.isBefore(DateTime.now()) ? 'wasExpectedBy' : 'expectedBy')} ${_when(result.expectedBy)}',
                    style: TextStyle(
                      fontWeight: FontWeight.w600,
                      color: result.expectedBy!.isBefore(DateTime.now()) ? AppColors.rose : AppColors.ink,
                    ),
                  ),
                ],
                if (result.lastUpdateAt != null) ...[
                  const SizedBox(height: 4),
                  Text('${t('lastUpdate')} ${_when(result.lastUpdateAt)}',
                      style: const TextStyle(color: AppColors.muted, fontSize: 12)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _timeline() {
    final stages = result.stages;
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _title(t('timeline')),
          for (var i = 0; i < stages.length; i++) _stageRow(stages[i], last: i == stages.length - 1),
        ],
      ),
    );
  }

  Widget _stageRow(CaseStage stage, {required bool last}) {
    final done = stage.state == 'done';
    final current = stage.state == 'current';
    final color = done ? AppColors.emerald : current ? AppColors.indigo : const Color(0xFFCBD5E1);
    final time = done
        ? _when(stage.at)
        : current
            ? [
                if (stage.detail != null) t('detail_${stage.detail}'),
                if (stage.at != null) '${t('since')} ${_when(stage.at)}',
              ].join(' · ')
            : t('notStarted');
    return IntrinsicHeight(
      child: Row(
        key: Key('stage-${stage.key}-${stage.state}'),
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Column(
            children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: done || current ? color : AppColors.surface,
                  border: Border.all(color: color, width: 2),
                ),
                child: Icon(
                  done ? Icons.check : _stageIcons[stage.key] ?? Icons.circle,
                  size: 16,
                  color: done || current ? Colors.white : AppColors.muted,
                ),
              ),
              if (!last)
                Expanded(child: Container(width: 2, color: done ? AppColors.emerald : AppColors.border)),
            ],
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(top: 4, bottom: last ? 0 : 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    t('stage_${stage.key}'),
                    style: TextStyle(
                      fontWeight: current ? FontWeight.w800 : FontWeight.w600,
                      color: done || current ? AppColors.ink : AppColors.muted,
                    ),
                  ),
                  if (time.isNotEmpty)
                    Text(time, style: const TextStyle(color: AppColors.muted, fontSize: 12)),
                  if (current && stage.dueAt != null)
                    Text('${t('dueBy')} ${_when(stage.dueAt)}',
                        style: const TextStyle(color: AppColors.muted, fontSize: 12)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _why() {
    final dept = departmentLabel(result.responsibleDepartmentId, controller.departments);
    final category = result.categoryLabel ?? '';
    final deptLine = t('deptWhy_${result.departmentReasonCode ?? 'CATEGORY'}')
        .replaceAll('{dept}', dept)
        .replaceAll('{category}', category);
    final String handling;
    switch (result.handledBy) {
      case 'AI':
        handling = t('aiWhy');
        break;
      case 'HUMAN':
        final key = 'humanWhy_${result.handlingReasonCode}';
        final reason = t(key);
        handling = reason == key ? t('humanWhy_OTHER') : reason;
        break;
      default:
        handling = t('routingWhy');
    }
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _title(t('whyTitle')),
          _line(Icons.account_balance_outlined, deptLine),
          const SizedBox(height: 8),
          _line(result.handledBy == 'AI' ? Icons.auto_awesome_outlined : Icons.person_outline, handling),
        ],
      ),
    );
  }

  Widget _line(IconData icon, String text) => Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: AppColors.indigo),
          const SizedBox(width: 10),
          Expanded(child: Text(text)),
        ],
      );

  Widget _details() {
    Widget row(String label, String? value) => value == null || value.isEmpty
        ? const SizedBox.shrink()
        : Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(width: 110, child: Text(label, style: const TextStyle(color: AppColors.muted, fontSize: 13))),
                Expanded(child: Text(value)),
              ],
            ),
          );
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _title(t('caseDetails')),
          row(t('category'), result.categoryLabel),
          row(t('department'), departmentLabel(result.responsibleDepartmentId, controller.departments)),
          row(t('area'), result.broadLocationTaluka),
          row(t('incident'), result.incidentCode == null ? null : '#${result.incidentCode}'),
          row(t('disputes'), result.disputeCount > 0 ? '${result.disputeCount}' : null),
          if (result.proofPhotoRequired && result.resolutionPhotos.isEmpty && result.currentStage != 'closed')
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(t('proofRequired'), style: const TextStyle(color: AppColors.rose)),
            ),
          row(t('yourComplaint'), result.scrubbedSummary),
        ],
      ),
    );
  }

  Widget _feedback() {
    final hasSavedReceipt = controller.receiptTokenFor(result.grievanceId) != null;
    final owned = controller.ownedCaseIds.contains(result.grievanceId);
    void send(String decision) =>
        controller.sendTrackFeedback(decision, overrideReceiptToken: receiptController.text);
    return _card(
      border: AppColors.indigo,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _title(t(result.canFeedback ? (result.status == 'CLOSED' ? 'reopenCase' : 'isItFixed') : 'proofAccess')),
          if (!hasSavedReceipt && !owned) ...[
            TextField(
              key: const Key('track-receipt-token'),
              controller: receiptController,
              decoration: InputDecoration(
                labelText: t('receiptToken'),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                isDense: true,
              ),
            ),
            const SizedBox(height: 10),
          ],
          if (result.canFeedback) Row(
            children: [
              if (result.status != 'CLOSED') Expanded(
                child: FilledButton(
                  key: const Key('confirm-resolution'),
                  style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
                  onPressed: controller.trackBusy ? null : () => send('CONFIRM'),
                  child: Text(t('confirmResolution')),
                ),
              ),
              if (result.status != 'CLOSED' && result.canDispute) const SizedBox(width: 8),
              if (result.canDispute) Expanded(
                child: OutlinedButton(
                  key: const Key('dispute-resolution'),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(0, 48)),
                  onPressed: controller.trackBusy ? null : () => send('DISPUTE'),
                  child: Text(t('disputeResolution')),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  String _photoUrl(ResolutionPhoto photo) {
    final base = AppConfig.apiBaseUrl.replaceAll(RegExp(r'/$'), '');
    final raw = photo.previewUrl.startsWith('http') ? photo.previewUrl : '$base${photo.previewUrl}';
    final token = controller.receiptTokenFor(result.grievanceId) ?? receiptController.text.trim();
    if (token.isEmpty || controller.ownedCaseIds.contains(result.grievanceId)) return raw;
    return '$raw${raw.contains('?') ? '&' : '?'}receipt_token=${Uri.encodeQueryComponent(token)}';
  }

  Widget _outcome(BuildContext context, {required bool showPhotos}) {
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _title(t('actionTaken')),
          if ((result.resolutionText ?? '').trim().isNotEmpty) Text(result.resolutionText!),
          if (showPhotos && result.resolutionPhotos.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final photo in result.resolutionPhotos)
                  InkWell(
                    onTap: () => showDialog<void>(
                      context: context,
                      builder: (_) => Dialog(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Flexible(
                              child: InteractiveViewer(
                                child: Image.network(_photoUrl(photo), headers: controller.accountApi?.citizenHeaders, fit: BoxFit.contain),
                              ),
                            ),
                            if ((photo.caption ?? '').isNotEmpty)
                              Padding(padding: const EdgeInsets.all(12), child: Text(photo.caption!)),
                          ],
                        ),
                      ),
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(10),
                      child: Image.network(
                        _photoUrl(photo),
                        headers: controller.accountApi?.citizenHeaders,
                        width: 120,
                        height: 90,
                        fit: BoxFit.cover,
                        errorBuilder: (_, __, ___) => Container(
                          width: 120,
                          height: 90,
                          color: AppColors.canvas,
                          child: const Icon(Icons.broken_image_outlined),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

const _months = <String, List<String>>{
  'en': ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
  'hi': ['जन', 'फ़र', 'मार्च', 'अप्रै', 'मई', 'जून', 'जुल', 'अग', 'सित', 'अक्टू', 'नव', 'दिस'],
  'mr': ['जाने', 'फेब्रु', 'मार्च', 'एप्रि', 'मे', 'जून', 'जुलै', 'ऑग', 'सप्टें', 'ऑक्टो', 'नोव्हें', 'डिसें'],
};

/// Local date and time, e.g. "26 Dec 2026, 2:45 PM".
String formatWhen(DateTime value, String lang) {
  final d = value.toLocal();
  final month = (_months[lang] ?? _months['en']!)[d.month - 1];
  final hour = d.hour % 12 == 0 ? 12 : d.hour % 12;
  return '${d.day} $month ${d.year}, $hour:${d.minute.toString().padLeft(2, '0')} ${d.hour < 12 ? 'AM' : 'PM'}';
}
