import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api/models.dart';
import '../theme.dart';

class ReceiptCard extends StatefulWidget {
  const ReceiptCard({
    super.key,
    required this.result,
    required this.submittedLabel,
    required this.routedLabel,
    required this.receiptLabel,
    required this.copiedLabel,
    required this.trackLabel,
    required this.anotherLabel,
    required this.onTrack,
    required this.onAnother,
  });

  final ConfirmCommitResponse result;
  final String submittedLabel;
  final String routedLabel;
  final String receiptLabel;
  final String copiedLabel;
  final String trackLabel;
  final String anotherLabel;
  final VoidCallback onTrack;
  final VoidCallback onAnother;

  @override
  State<ReceiptCard> createState() => _ReceiptCardState();
}

class _ReceiptCardState extends State<ReceiptCard> {
  bool _copied = false;

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('receipt-card'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.emerald.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(
                      color: AppColors.emeraldSoft,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      widget.routedLabel,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: AppColors.emerald,
                        fontWeight: FontWeight.w600,
                        fontSize: 12,
                      ),
                    ),
                  ),
                ),
              ),
              const Icon(Icons.check_circle, color: AppColors.emerald),
            ],
          ),
          const SizedBox(height: 10),
          Text(widget.submittedLabel,
              style:
                  const TextStyle(fontWeight: FontWeight.w700, fontSize: 18)),
          const SizedBox(height: 12),
          Material(
            color: AppColors.emeraldSoft,
            borderRadius: BorderRadius.circular(12),
            child: InkWell(
              key: const Key('open-receipt-status'),
              onTap: widget.onTrack,
              borderRadius: BorderRadius.circular(12),
              child: Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppColors.emeraldSoft,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(widget.receiptLabel,
                              style: const TextStyle(
                                  fontSize: 12, color: AppColors.emerald)),
                          Text(
                            widget.result.displayId,
                            key: const Key('receipt-id'),
                            style: const TextStyle(
                              fontFamily: 'monospace',
                              fontWeight: FontWeight.w700,
                              fontSize: 20,
                              color: AppColors.emerald,
                            ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      key: const Key('copy-receipt'),
                      tooltip: 'Copy',
                      onPressed: () async {
                        final messenger = ScaffoldMessenger.of(context);
                        setState(() => _copied = true);
                        try {
                          await Clipboard.setData(
                              ClipboardData(text: widget.result.displayId));
                        } catch (_) {}
                        if (!mounted) return;
                        messenger.showSnackBar(
                          SnackBar(content: Text(widget.copiedLabel)),
                        );
                      },
                      icon: Icon(
                        _copied ? Icons.check : Icons.copy_rounded,
                        key: Key(_copied ? 'copy-done' : 'copy-idle'),
                        color: AppColors.emerald,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: FilledButton(
                  key: const Key('receipt-track'),
                  onPressed: widget.onTrack,
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.indigo,
                    minimumSize: const Size.fromHeight(48),
                  ),
                  child: Text(widget.trackLabel),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton(
                  key: const Key('file-another'),
                  onPressed: widget.onAnother,
                  style: OutlinedButton.styleFrom(
                      minimumSize: const Size.fromHeight(48)),
                  child: Text(widget.anotherLabel),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
