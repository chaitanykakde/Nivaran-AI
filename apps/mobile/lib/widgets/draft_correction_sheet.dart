import 'package:flutter/material.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

/// Collect a correction without submitting or replacing the existing draft.
class DraftCorrectionSheet extends StatefulWidget {
  const DraftCorrectionSheet({super.key, required this.controller});
  final IntakeController controller;
  @override
  State<DraftCorrectionSheet> createState() => _DraftCorrectionSheetState();
}

class _DraftCorrectionSheetState extends State<DraftCorrectionSheet> {
  final _text = TextEditingController();
  final _form = GlobalKey<FormState>();
  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.controller.t;
    return SafeArea(
        child: SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(
                24, 12, 24, MediaQuery.viewInsetsOf(context).bottom + 24),
            child: Form(
                key: _form,
                child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(children: [
                        const Icon(Icons.edit_note_rounded,
                            color: AppColors.indigoDeep),
                        const SizedBox(width: 10),
                        Expanded(
                            child: Text(t('editDetails'),
                                style: Theme.of(context).textTheme.titleLarge)),
                        IconButton(
                            tooltip: MaterialLocalizations.of(context)
                                .closeButtonTooltip,
                            onPressed: () => Navigator.pop(context),
                            icon: const Icon(Icons.close))
                      ]),
                      const SizedBox(height: 12),
                      Text(t('editDetailsHelp'),
                          style: const TextStyle(
                              color: AppColors.muted, height: 1.5)),
                      if (widget.controller.session?.draftCard.scrubbedSummary
                          case final String summary) ...[
                        const SizedBox(height: 12),
                        Container(
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                                color: AppColors.indigoSoft,
                                borderRadius: BorderRadius.circular(12)),
                            child: Text(summary))
                      ],
                      const SizedBox(height: 18),
                      TextFormField(
                          key: const Key('draft-correction-field'),
                          controller: _text,
                          autofocus: true,
                          minLines: 3,
                          maxLines: 6,
                          maxLength: 2000,
                          decoration: InputDecoration(
                              labelText: t('correctionLabel'),
                              alignLabelWithHint: true,
                              border: const OutlineInputBorder()),
                          validator: (value) => (value?.trim().isEmpty ?? true)
                              ? t('correctionRequired')
                              : null),
                      const SizedBox(height: 16),
                      FilledButton.icon(
                          key: const Key('save-draft-correction'),
                          onPressed: () {
                            if (_form.currentState!.validate()) {
                              Navigator.pop(context, _text.text.trim());
                            }
                          },
                          icon: const Icon(Icons.refresh_rounded),
                          label: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 14),
                              child: Text(t('updateDraft')))),
                    ]))));
  }
}
