import 'package:flutter/material.dart';

import '../../theme.dart';
import 'impact_content.dart';
import 'lazy_asset_image.dart';

String _word(String key, String language) =>
    landingWords[key]!.inLanguage(language);

/// Citizen-centred editorial additions; all navigation is delegated to existing entry actions.
class CivicImpactSections extends StatelessWidget {
  const CivicImpactSections({super.key, required this.language});
  final String language;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 48),
        Text(_word('eyebrow', language),
            style: const TextStyle(
                color: AppColors.indigoDeep,
                fontSize: 12,
                letterSpacing: 1.4,
                fontWeight: FontWeight.w800)),
        const SizedBox(height: 12),
        Text(_word('title', language),
            style: Theme.of(context).textTheme.displayMedium?.copyWith(
                fontSize: MediaQuery.sizeOf(context).width < 600 ? 32 : 43,
                height: 1.15)),
        const SizedBox(height: 14),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 780),
          child: Text(_word('intro', language),
              style: const TextStyle(
                  color: AppColors.muted, fontSize: 17, height: 1.6)),
        ),
        const SizedBox(height: 28),
        _CitizenRoles(language: language),
        const SizedBox(height: 48),
        Text(_word('examples', language),
            style: Theme.of(context)
                .textTheme
                .headlineSmall
                ?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 10),
        Text(_word('illustration', language),
            style: const TextStyle(
                color: AppColors.muted, height: 1.5, fontSize: 13)),
        const SizedBox(height: 22),
        LayoutBuilder(builder: (context, box) {
          final columns = box.maxWidth >= 760 ? 2 : 1;
          final width = (box.maxWidth - (columns - 1) * 20) / columns;
          return Wrap(spacing: 20, runSpacing: 24, children: [
            for (final story in civicStories)
              SizedBox(
                  width: width,
                  child: _ImpactCard(
                      key: ValueKey('impact-${story.id}'),
                      story: story,
                      language: language)),
          ]);
        }),
        const SizedBox(height: 44),
        _MunicipalAction(language: language),
      ],
    );
  }
}

class _CitizenRoles extends StatelessWidget {
  const _CitizenRoles({required this.language});
  final String language;

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final columns = box.maxWidth >= 760 ? 3 : 1;
        final width = (box.maxWidth - (columns - 1) * 14) / columns;
        return Wrap(spacing: 14, runSpacing: 14, children: [
          for (final (icon, title, body, number) in [
            (Icons.location_on_outlined, 'notice', 'noticeBody', '01'),
            (Icons.favorite_border_rounded, 'care', 'careBody', '02'),
            (Icons.fact_check_outlined, 'verify', 'verifyBody', '03'),
          ])
            SizedBox(
                width: width,
                child: Material(
                  color: AppColors.surface,
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(18),
                      side: const BorderSide(color: AppColors.border)),
                  child: Padding(
                      padding: const EdgeInsets.all(22),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Icon(icon, color: AppColors.indigo, size: 25),
                            const Spacer(),
                            Text(number,
                                style: const TextStyle(
                                    color: AppColors.muted, fontSize: 12)),
                          ]),
                          const SizedBox(height: 18),
                          Text(_word(title, language),
                              style: const TextStyle(
                                  fontWeight: FontWeight.w800, fontSize: 17)),
                          const SizedBox(height: 8),
                          Text(_word(body, language),
                              style: const TextStyle(
                                  color: AppColors.muted, height: 1.5)),
                        ],
                      )),
                )),
        ]);
      });
}

class _ImpactCard extends StatelessWidget {
  const _ImpactCard({super.key, required this.story, required this.language});
  final CivicStory story;
  final String language;

  @override
  Widget build(BuildContext context) => Material(
        color: AppColors.surface,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(20),
            side: const BorderSide(color: AppColors.border)),
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          BeforeAfterComparison(story: story, language: language),
          Padding(
              padding: const EdgeInsets.fromLTRB(22, 20, 22, 22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(story.team.inLanguage(language).toUpperCase(),
                      style: const TextStyle(
                          color: AppColors.indigoDeep,
                          letterSpacing: .7,
                          fontSize: 11,
                          fontWeight: FontWeight.w800)),
                  const SizedBox(height: 8),
                  Text(story.title.inLanguage(language),
                      style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontSize: 23,
                          fontWeight: FontWeight.w700,
                          height: 1.2)),
                  const SizedBox(height: 10),
                  Text(story.impact.inLanguage(language),
                      style: const TextStyle(
                          color: AppColors.muted, height: 1.55)),
                  const SizedBox(height: 18),
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                        color: AppColors.indigoSoft,
                        borderRadius: BorderRadius.circular(12)),
                    child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(Icons.person_outline,
                              color: AppColors.indigoDeep, size: 20),
                          const SizedBox(width: 10),
                          Expanded(
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                Text(_word('reportTip', language),
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 13)),
                                const SizedBox(height: 4),
                                Text(story.report.inLanguage(language),
                                    style: const TextStyle(
                                        color: AppColors.muted,
                                        fontSize: 13,
                                        height: 1.45)),
                              ])),
                        ]),
                  ),
                ],
              )),
        ]),
      );
}

/// Both image planes keep identical dimensions while the reveal clip moves.
/// A real Slider preserves keyboard/touch accessibility, unlike a drag-only image.
class BeforeAfterComparison extends StatefulWidget {
  const BeforeAfterComparison(
      {super.key, required this.story, required this.language});
  final CivicStory story;
  final String language;

  @override
  State<BeforeAfterComparison> createState() => _BeforeAfterComparisonState();
}

class _BeforeAfterComparisonState extends State<BeforeAfterComparison> {
  double _reveal = .5;

  @override
  Widget build(BuildContext context) {
    final language = widget.language;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      LayoutBuilder(builder: (context, box) {
        final width = box.maxWidth;
        final height = width / 1.5;
        return Semantics(
          label:
              '${widget.story.before.inLanguage(language)} ${widget.story.after.inLanguage(language)}',
          child: GestureDetector(
            onHorizontalDragUpdate: (details) => setState(() {
              _reveal = (_reveal + details.delta.dx / width).clamp(0.0, 1.0);
            }),
            child: SizedBox(
                key: Key('compare-image-${widget.story.id}'),
                height: height,
                child: Stack(fit: StackFit.expand, children: [
                  _ImageHalf(
                      asset: widget.story.image,
                      width: width,
                      height: height,
                      before: false),
                  ClipRect(
                    clipper: _RevealClip(_reveal),
                    child: _ImageHalf(
                        asset: widget.story.image,
                        width: width,
                        height: height,
                        before: true),
                  ),
                  Positioned(
                      top: 14,
                      left: 14,
                      child: _ImageLabel(_word('before', language))),
                  Positioned(
                      top: 14,
                      right: 14,
                      child: _ImageLabel(_word('after', language))),
                  Positioned(
                      left: width * _reveal - 1,
                      top: 0,
                      bottom: 0,
                      child: Container(width: 2, color: Colors.white)),
                  Positioned(
                      left: (width * _reveal - 20).clamp(0.0, width - 40),
                      top: height / 2 - 20,
                      child: IgnorePointer(
                          child: Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                            color: AppColors.surface,
                            shape: BoxShape.circle,
                            boxShadow: [
                              BoxShadow(
                                  color: Colors.black.withValues(alpha: .15),
                                  blurRadius: 8)
                            ]),
                        child: const Icon(Icons.swap_horiz_rounded,
                            color: AppColors.indigoDeep),
                      ))),
                  const Positioned(
                      left: 0,
                      right: 0,
                      bottom: 0,
                      height: 92,
                      child: IgnorePointer(
                          child: DecoratedBox(
                              decoration: BoxDecoration(
                                  gradient: LinearGradient(
                                      begin: Alignment.topCenter,
                                      end: Alignment.bottomCenter,
                                      colors: [
                            Colors.transparent,
                            Color(0xBB102F2C)
                          ]))))),
                  Positioned(
                      left: 12,
                      right: 12,
                      bottom: 29,
                      child: Semantics(
                        label: _word('slider', language),
                        child: SliderTheme(
                            data: SliderTheme.of(context).copyWith(
                                activeTrackColor: Colors.white,
                                inactiveTrackColor: Colors.white54,
                                thumbColor: const Color(0xFFF3CB76),
                                overlayColor: Colors.white24),
                            child: Slider(
                              key: Key('compare-${widget.story.id}'),
                              value: _reveal,
                              semanticFormatterCallback: (value) =>
                                  '${(value * 100).round()}% ${_word('before', language)}',
                              onChanged: (value) =>
                                  setState(() => _reveal = value),
                            )),
                      )),
                  Positioned(
                      left: 14,
                      right: 14,
                      bottom: 10,
                      child: Row(children: [
                        Flexible(
                            child: _ImageLabel(_word('demo', language),
                                small: true)),
                        const SizedBox(width: 10),
                        Expanded(
                            child: Text(_word('drag', language),
                                textAlign: TextAlign.right,
                                style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600))),
                      ])),
                ])),
          ),
        );
      }),
    ]);
  }
}

class _RevealClip extends CustomClipper<Rect> {
  const _RevealClip(this.fraction);
  final double fraction;
  @override
  Rect getClip(Size size) =>
      Rect.fromLTWH(0, 0, size.width * fraction, size.height);
  @override
  bool shouldReclip(_RevealClip oldClipper) => oldClipper.fraction != fraction;
}

class _ImageHalf extends StatelessWidget {
  const _ImageHalf(
      {required this.asset,
      required this.width,
      required this.height,
      required this.before});
  final String asset;
  final double width;
  final double height;
  final bool before;
  @override
  Widget build(BuildContext context) => ClipRect(
          child: OverflowBox(
        alignment: before ? Alignment.centerLeft : Alignment.centerRight,
        minWidth: width * 2,
        maxWidth: width * 2,
        minHeight: height,
        maxHeight: height,
        child: LazyAssetImage(asset,
            width: width * 2,
            height: height,
            fit: BoxFit.cover,
            cacheWidth: 1600,
            excludeFromSemantics: true),
      ));
}

class _ImageLabel extends StatelessWidget {
  const _ImageLabel(this.text, {this.small = false});
  final String text;
  final bool small;
  @override
  Widget build(BuildContext context) => Container(
        constraints: const BoxConstraints(maxWidth: 240),
        padding: EdgeInsets.symmetric(
            horizontal: small ? 9 : 12, vertical: small ? 5 : 7),
        decoration: BoxDecoration(
            color: AppColors.shield.withValues(alpha: .9),
            borderRadius: BorderRadius.circular(8)),
        child: Text(text,
            style: TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w600,
                fontSize: small ? 10 : 12)),
      );
}

class _MunicipalAction extends StatelessWidget {
  const _MunicipalAction({required this.language});
  final String language;
  @override
  Widget build(BuildContext context) => Material(
        color: AppColors.surface,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(20),
            side: const BorderSide(color: AppColors.border)),
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const AspectRatio(
              aspectRatio: 1978 / 528,
              child: LazyAssetImage('assets/nwcmc-official-building.jpg',
                  fit: BoxFit.cover,
                  semanticLabel:
                      'Nanded City Municipal Corporation office and cleanliness campaign, published on the official municipal website')),
          Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Image.asset('assets/nwcmc-emblem.png',
                        width: 54,
                        height: 70,
                        cacheWidth: 140,
                        semanticLabel:
                            'Nanded City Municipal Corporation emblem'),
                    const SizedBox(width: 16),
                    Expanded(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                          Text(_word('roleTitle', language),
                              style: Theme.of(context)
                                  .textTheme
                                  .headlineSmall
                                  ?.copyWith(fontWeight: FontWeight.w700)),
                          const SizedBox(height: 5),
                          const Text(
                              'Nanded City Municipal Corporation',
                              style: TextStyle(
                                  color: AppColors.muted, fontSize: 13)),
                        ])),
                  ]),
                  const SizedBox(height: 18),
                  Text(_word('roleBody', language),
                      style:
                          const TextStyle(color: AppColors.muted, height: 1.6)),
                  const SizedBox(height: 18),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: const AspectRatio(
                        aspectRatio: 1600 / 427,
                        child: LazyAssetImage(
                            'assets/nanded-official-landmarks.jpg',
                            width: double.infinity,
                            fit: BoxFit.fitWidth,
                            semanticLabel:
                                'Nanded landmarks, as pictured on the official municipal website')),
                  ),
                  const SizedBox(height: 22),
                  Text(_word('nandedTitle', language),
                      style: Theme.of(context)
                          .textTheme
                          .titleLarge
                          ?.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 10),
                  Text(_word('nandedBody', language),
                      style:
                          const TextStyle(color: AppColors.muted, height: 1.6)),
                  const SizedBox(height: 16),
                  for (final (icon, title, body) in [
                    (Icons.water_outlined, 'riverTitle', 'riverBody'),
                    (
                      Icons.account_balance_outlined,
                      'heritageTitle',
                      'heritageBody'
                    ),
                    (Icons.groups_outlined, 'localTitle', 'localBody'),
                  ])
                    Padding(
                        padding: const EdgeInsets.only(bottom: 16),
                        child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Icon(icon, color: AppColors.indigoDeep, size: 22),
                              const SizedBox(width: 12),
                              Expanded(
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                    Text(_word(title, language),
                                        style: const TextStyle(
                                            fontWeight: FontWeight.w700)),
                                    const SizedBox(height: 5),
                                    Text(_word(body, language),
                                        style: const TextStyle(
                                            color: AppColors.muted,
                                            height: 1.5))
                                  ]))
                            ])),
                  Text(_word('citySource', language),
                      style: const TextStyle(
                          color: AppColors.muted, fontSize: 11)),
                  const SelectableText(
                      'maharashtratourism.gov.in/districts/nanded/',
                      style:
                          TextStyle(color: AppColors.indigoDeep, fontSize: 11)),
                  const SizedBox(height: 18),
                  const Divider(),
                  const SizedBox(height: 10),
                  Text(_word('source', language),
                      style: const TextStyle(
                          color: AppColors.muted, fontSize: 11, height: 1.5)),
                  const SelectableText('nwcmc.gov.in',
                      style:
                          TextStyle(color: AppColors.indigoDeep, fontSize: 12)),
                ],
              )),
        ]),
      );
}

class CitizenRecognition extends StatelessWidget {
  const CitizenRecognition(
      {super.key,
      required this.language,
      required this.onSignIn,
      required this.onAnonymous});
  final String language;
  final VoidCallback onSignIn;
  final VoidCallback onAnonymous;
  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(28),
        decoration: BoxDecoration(
            color: AppColors.shield, borderRadius: BorderRadius.circular(22)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Icon(Icons.volunteer_activism_outlined,
              color: Color(0xFFF3CB76), size: 30),
          const SizedBox(height: 16),
          Text(_word('residents', language),
              style: Theme.of(context)
                  .textTheme
                  .headlineSmall
                  ?.copyWith(color: Colors.white, fontWeight: FontWeight.w700)),
          const SizedBox(height: 12),
          Text(_word('residentsBody', language),
              style: const TextStyle(color: Color(0xFFDCF1EA), height: 1.6)),
          const SizedBox(height: 20),
          Text(_word('finalBody', language),
              style: const TextStyle(color: Color(0xFFDCF1EA), height: 1.5)),
          const SizedBox(height: 20),
          Wrap(spacing: 12, runSpacing: 12, children: [
            FilledButton.icon(
                onPressed: onSignIn,
                icon: const Icon(Icons.login_rounded),
                style: FilledButton.styleFrom(
                    backgroundColor: const Color(0xFFF3CB76),
                    foregroundColor: AppColors.shield),
                label: Text(const CivicText(
                        'Sign in to get started',
                        'शुरू करने के लिए साइन इन करें',
                        'सुरुवात करण्यासाठी साइन इन करा')
                    .inLanguage(language))),
            OutlinedButton(
                onPressed: onAnonymous,
                style: OutlinedButton.styleFrom(
                    foregroundColor: Colors.white,
                    side: const BorderSide(color: Color(0xFFC1DAD2))),
                child: Text(const CivicText('Continue anonymously',
                        'गुमनाम रूप से जारी रखें', 'निनावी पुढे जा')
                    .inLanguage(language))),
          ]),
        ]),
      );
}
