import 'package:flutter/material.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

Future<void> showTrackSheet(
  BuildContext context,
  IntakeController controller, {
  String? prefill,
}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (ctx) => TrackSheet(controller: controller, prefill: prefill),
  );
}

class TrackSheet extends StatefulWidget {
  const TrackSheet({super.key, required this.controller, this.prefill});

  final IntakeController controller;
  final String? prefill;

  @override
  State<TrackSheet> createState() => _TrackSheetState();
}

class _TrackSheetState extends State<TrackSheet> {
  late final TextEditingController _id;

  @override
  void initState() {
    super.initState();
    _id = TextEditingController(text: widget.prefill ?? '');
    widget.controller.addListener(_onChange);
    if ((widget.prefill ?? '').isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        widget.controller.lookup(widget.prefill!);
      });
    }
  }

  @override
  void dispose() {
    widget.controller.removeListener(_onChange);
    _id.dispose();
    super.dispose();
  }

  void _onChange() {
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final result = c.trackResult;
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(c.t('track'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18)),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextField(
                  key: const Key('track-field'),
                  controller: _id,
                  decoration: InputDecoration(
                    hintText: c.t('enterGrv'),
                    border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(
                key: const Key('track-lookup'),
                onPressed: c.trackBusy ? null : () => c.lookup(_id.text),
                child: Text(c.t('lookup')),
              ),
            ],
          ),
          if (c.recentReceipts.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              children: [
                for (final r in c.recentReceipts.take(6))
                  ActionChip(
                    key: Key('recent-${r.grievanceId}'),
                    label: Text('#${r.grievanceId}'),
                    onPressed: () {
                      _id.text = r.grievanceId;
                      c.lookup(r.grievanceId);
                    },
                  ),
              ],
            ),
          ],
          const SizedBox(height: 12),
          if (c.trackBusy) const LinearProgressIndicator(),
          if (c.trackError != null)
            Text(c.trackError!, style: const TextStyle(color: AppColors.rose)),
          if (result != null) _StatusBlock(controller: c, result: result),
        ],
      ),
    );
  }
}

class _StatusBlock extends StatelessWidget {
  const _StatusBlock({required this.controller, required this.result});

  final IntakeController controller;
  final GrievanceStatus result;

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('track-result'),
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.canvas,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('#${result.grievanceId}', style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          Text('${controller.t('status')}: ${result.status}'),
          if (result.categoryLabel != null) Text(result.categoryLabel!),
          if (result.responsibleDepartmentId != null)
            Text(departmentLabel(result.responsibleDepartmentId, controller.departments)),
          if (result.broadLocationTaluka != null) Text(result.broadLocationTaluka!),
          if (result.scrubbedSummary != null) ...[
            const SizedBox(height: 6),
            Text(result.scrubbedSummary!, style: const TextStyle(color: AppColors.muted)),
          ],
          const SizedBox(height: 8),
          Text(controller.t('timeline'), style: const TextStyle(fontWeight: FontWeight.w600)),
          Text('SUBMITTED → ${result.status}'),
          if (result.canFeedback) ...[
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: FilledButton(
                    key: const Key('confirm-resolution'),
                    onPressed: controller.trackBusy
                        ? null
                        : () => controller.sendTrackFeedback('CONFIRM'),
                    child: Text(controller.t('confirmResolution')),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    key: const Key('dispute-resolution'),
                    onPressed: controller.trackBusy
                        ? null
                        : () => controller.sendTrackFeedback('DISPUTE'),
                    child: Text(controller.t('disputeResolution')),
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
