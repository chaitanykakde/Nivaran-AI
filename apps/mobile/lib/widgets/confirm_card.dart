import 'package:flutter/material.dart';

import '../api/models.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

class ConfirmCard extends StatelessWidget {
  const ConfirmCard({
    super.key,
    required this.controller,
    required this.onConfirm,
    required this.onEdit,
  });

  final IntakeController controller;
  final VoidCallback onConfirm;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final session = controller.session!;
    final card = session.draftCard;
    final urgency = (card.urgency ?? 'MEDIUM').toUpperCase();
    final privacy = session.showPrivacyShield;
    return Container(
      key: const Key('review-card'),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (privacy)
            Container(
              key: const Key('privacy-shield'),
              color: AppColors.shield,
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.verified_user, color: Colors.white, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _privacyText(session),
                      style: const TextStyle(color: Colors.white, fontSize: 13, height: 1.35),
                    ),
                  ),
                ],
              ),
            ),
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    const Icon(Icons.fact_check_outlined, color: AppColors.indigo, size: 20),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        controller.t('reviewTitle'),
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
                      ),
                    ),
                    _UrgencyPill(urgency: urgency),
                  ],
                ),
                const SizedBox(height: 14),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: _Meta(
                        label: controller.t('category'),
                        value: card.categoryLabel ?? card.categoryId ?? '—',
                      ),
                    ),
                    Expanded(
                      child: _Meta(
                        label: controller.t('department'),
                        value: departmentLabel(
                          card.responsibleDepartmentId,
                          controller.departments,
                        ),
                      ),
                    ),
                  ],
                ),
                if (session.isCompound || card.isCompound) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: [
                      for (final id in card.secondaryCategoryIds)
                        Chip(
                          key: Key('secondary-$id'),
                          label: Text(id, style: const TextStyle(fontSize: 12)),
                          visualDensity: VisualDensity.compact,
                        ),
                      Chip(
                        key: const Key('compound-badge'),
                        label: Text(controller.t('compound')),
                        backgroundColor: AppColors.indigoSoft,
                        visualDensity: VisualDensity.compact,
                      ),
                    ],
                  ),
                ],
                const SizedBox(height: 12),
                _Meta(
                  label: controller.t('location'),
                  value: _location(card),
                ),
                if (card.addressFromGps && (card.address ?? '').isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(
                      controller.t('mapSuggestedAddress'),
                      style: const TextStyle(
                          color: AppColors.muted, fontSize: 12, height: 1.35),
                    ),
                  ),
                if ((controller.confirmedMapAddress ?? '').isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Container(
                      key: const Key('google-map-address'),
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppColors.indigoSoft,
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(controller.confirmedMapAddress!),
                          const SizedBox(height: 4),
                          const Text('Google Maps',
                              style: TextStyle(
                                  color: AppColors.muted, fontSize: 12)),
                        ],
                      ),
                    ),
                  )
                else if ((controller.confirmedMapAddress ?? '').isEmpty &&
                    card.locationSource == 'GPS' &&
                    (card.address ?? '').isEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(
                      controller.t('mapNoStreetAddress'),
                      style: const TextStyle(
                          color: AppColors.muted, fontSize: 12, height: 1.35),
                    ),
                  ),
                if (card.latitude != null && card.longitude != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: Container(
                        key: const Key('gps-badge'),
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: AppColors.emeraldSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          '${controller.t('gpsPin')} (${card.latitude!.toStringAsFixed(5)}, ${card.longitude!.toStringAsFixed(5)})',
                          style: const TextStyle(
                            color: AppColors.emerald,
                            fontWeight: FontWeight.w600,
                            fontSize: 12,
                          ),
                        ),
                      ),
                    ),
                  ),
                if ((session.attachments).isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 10,
                    runSpacing: 10,
                    children: [
                      for (final item in session.attachments)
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
                                key: Key('confirm-remove-photo-${item.id}'),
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
                                  child: const Icon(Icons.close, size: 14, color: Colors.white),
                                ),
                              ),
                            ),
                          ],
                        ),
                    ],
                  ),
                ],
                if (session.needsLocationTriage ||
                    (card.broadLocationTaluka == null || card.broadLocationTaluka!.isEmpty))
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: Container(
                        key: const Key('triage-badge'),
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: AppColors.amberSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          controller.t('triage'),
                          style: const TextStyle(
                            color: AppColors.amber,
                            fontWeight: FontWeight.w600,
                            fontSize: 12,
                          ),
                        ),
                      ),
                    ),
                  ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF1F5F9),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(
                    controller.t('disclaimer'),
                    style: const TextStyle(color: AppColors.muted, fontSize: 12),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton(
                        key: const Key('confirm-submit'),
                        onPressed: controller.busy ? null : onConfirm,
                        style: FilledButton.styleFrom(
                          backgroundColor: privacy ? AppColors.shield : AppColors.indigo,
                          minimumSize: const Size.fromHeight(48),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(999),
                          ),
                        ),
                        child: Text(controller.t('confirm')),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(
                      key: const Key('edit-details'),
                      onPressed: controller.busy ? null : onEdit,
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(0, 48),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(999),
                        ),
                      ),
                      child: Text(controller.t('editDetails')),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _privacyText(DraftSessionResponse session) {
    final anon = session.draftCard.anonRelayToken ?? 'ANON-XXXX';
    return 'Identity Protected • $anon Masked Relay • Assigned to Human Officer Only — Never Auto-Closed';
  }

  String _location(DraftCard card) {
    final locality = card.broadLocationLocality;
    if (locality != null && locality.isNotEmpty) return locality;
    final taluka = card.broadLocationTaluka;
    final address = card.address;
    final landmark = card.nearbyLandmark;
    final parts = <String>[
      if (address != null && address.isNotEmpty) address,
      if (landmark != null && landmark.isNotEmpty && landmark != address) landmark,
      if (taluka != null && taluka.isNotEmpty) taluka,
    ];
    return parts.isEmpty ? '—' : parts.join(', ');
  }
}

class _Meta extends StatelessWidget {
  const _Meta({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: AppColors.muted, fontSize: 12)),
        const SizedBox(height: 4),
        Text(value, style: const TextStyle(fontWeight: FontWeight.w600, height: 1.3)),
      ],
    );
  }
}

class _UrgencyPill extends StatelessWidget {
  const _UrgencyPill({required this.urgency});
  final String urgency;

  @override
  Widget build(BuildContext context) {
    final critical = urgency == 'CRITICAL' || urgency == 'HIGH';
    final medium = urgency == 'MEDIUM';
    final bg = critical
        ? AppColors.roseSoft
        : medium
            ? AppColors.amberSoft
            : AppColors.emeraldSoft;
    final fg = critical
        ? AppColors.rose
        : medium
            ? AppColors.amber
            : AppColors.emerald;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Text(urgency, style: TextStyle(color: fg, fontWeight: FontWeight.w700, fontSize: 11)),
    );
  }
}
