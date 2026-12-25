import 'package:flutter/material.dart';

import '../state/intake_controller.dart';
import '../theme.dart';
import '../widgets/voice_orb.dart';

class LiveVoiceView extends StatelessWidget {
  const LiveVoiceView({
    super.key,
    required this.controller,
    required this.onReviewCard,
  });

  final IntakeController controller;
  final VoidCallback onReviewCard;

  @override
  Widget build(BuildContext context) {
    final phaseLabel = switch (controller.livePhase) {
      LivePhase.listening => controller.t('listening'),
      LivePhase.thinking => controller.t('thinkingLive'),
      LivePhase.speaking => controller.t('speaking'),
      LivePhase.idle => controller.liveMuted ? controller.t('unmute') : controller.t('listening'),
    };
    final lastUser = controller.turns.reversed.where((t) => t.fromUser).map((t) => t.text);
    final lastAi = controller.turns.reversed.where((t) => !t.fromUser && !t.pending).map((t) => t.text);
    final chip = controller.session?.capturedChip() ?? '';

    return LiveBackdrop(
      child: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: Colors.white24),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 8,
                          height: 8,
                          decoration: const BoxDecoration(
                            color: AppColors.emerald,
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(controller.t('liveVoice'), style: const TextStyle(color: Colors.white)),
                      ],
                    ),
                  ),
                  GestureDetector(
                    onTap: () {
                      const order = ['en', 'hi', 'mr'];
                      final i = order.indexOf(controller.languageCode);
                      controller.setLanguage(order[(i + 1) % order.length]);
                    },
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      decoration: BoxDecoration(
                        color: const Color(0x334F46E5),
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        controller.t('autoLang'),
                        style: const TextStyle(color: Color(0xFFE0E7FF), fontSize: 12),
                      ),
                    ),
                  ),
                  TextButton(
                    key: const Key('cc-toggle'),
                    onPressed: controller.toggleCaptions,
                    style: TextButton.styleFrom(
                      foregroundColor: Colors.white,
                      minimumSize: const Size(48, 48),
                    ),
                    child: Text(
                      'CC',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: controller.captionsOn ? Colors.white : Colors.white54,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Column(
                children: [
                  const Spacer(),
                  VoiceOrb(
                    phase: controller.livePhase,
                    level: controller.audioLevel,
                    onTap: controller.bargeIn,
                  ),
                  const SizedBox(height: 16),
                  Text(
                    phaseLabel,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 22,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    controller.t('speakNaturally'),
                    style: const TextStyle(color: Colors.white70),
                  ),
                  const Spacer(),
                  if (controller.captionsOn)
                    Container(
                      width: double.infinity,
                      margin: const EdgeInsets.symmetric(horizontal: 16),
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: Colors.white12),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (controller.composerText.isNotEmpty)
                            Text(
                              '“${controller.composerText}”',
                              style: const TextStyle(color: Colors.white, height: 1.4),
                            )
                          else if (lastUser.isNotEmpty)
                            Text(
                              '“${lastUser.first}”',
                              style: const TextStyle(color: Colors.white, height: 1.4),
                            ),
                          if (lastAi.isNotEmpty) ...[
                            const SizedBox(height: 8),
                            Text(
                              'Nivaran-AI: ${lastAi.first}',
                              style: const TextStyle(color: Color(0xFFC7D2FE), height: 1.4),
                            ),
                          ],
                        ],
                      ),
                    ),
                  if (chip.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                      decoration: BoxDecoration(
                        color: const Color(0x334F46E5),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(color: const Color(0x66818CF8)),
                      ),
                      child: Text(chip, style: const TextStyle(color: Color(0xFFE0E7FF))),
                    ),
                  ],
                  if (controller.showConfirmCard) ...[
                    const SizedBox(height: 10),
                    FilledButton(
                      key: const Key('live-review-card'),
                      onPressed: onReviewCard,
                      style: FilledButton.styleFrom(backgroundColor: AppColors.indigo),
                      child: Text(controller.t('reviewConfirm')),
                    ),
                  ],
                  const SizedBox(height: 16),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  _RoundBtn(
                    key: const Key('live-mute'),
                    icon: controller.liveMuted ? Icons.mic_off : Icons.mic,
                    tooltip: controller.liveMuted ? controller.t('unmute') : controller.t('mute'),
                    onTap: controller.toggleMute,
                  ),
                  _RoundBtn(
                    key: const Key('switch-to-chat'),
                    icon: Icons.keyboard_alt_outlined,
                    tooltip: controller.t('switchChat'),
                    onTap: controller.switchToChat,
                  ),
                  _RoundBtn(
                    key: const Key('end-live'),
                    icon: Icons.close,
                    tooltip: controller.t('endLive'),
                    color: AppColors.rose,
                    onTap: controller.endLive,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _RoundBtn extends StatelessWidget {
  const _RoundBtn({
    super.key,
    required this.icon,
    required this.tooltip,
    required this.onTap,
    this.color,
  });

  final IconData icon;
  final String tooltip;
  final VoidCallback onTap;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tooltip,
      child: InkWell(
        onTap: onTap,
        customBorder: const CircleBorder(),
        child: Container(
          width: 64,
          height: 64,
          decoration: BoxDecoration(
            color: color ?? Colors.white.withValues(alpha: 0.08),
            shape: BoxShape.circle,
            border: color == null ? Border.all(color: Colors.white24) : null,
          ),
          child: Icon(icon, color: Colors.white, size: 26),
        ),
      ),
    );
  }
}
