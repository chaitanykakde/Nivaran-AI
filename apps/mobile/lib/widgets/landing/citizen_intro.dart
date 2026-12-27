import 'package:flutter/material.dart';
import '../../theme.dart';
import 'equal_height_grid.dart';
import 'impact_content.dart';
import 'loading_skeleton.dart';

String citizenCopy(String language, String en, String hi, String mr) =>
    CivicText(en, hi, mr).inLanguage(language);
String municipalName(String language) =>
    citizenCopy(language, 'Nanded', 'नांदेड़', 'नांदेड');
String municipalSubtitle(String language) => citizenCopy(language,
    'City Municipal Corporation', 'शहर महानगरपालिका', 'शहर महानगरपालिका');

class CitizenHero extends StatelessWidget {
  const CitizenHero(
      {super.key,
      required this.language,
      required this.onSignIn,
      required this.onAnonymous,
      required this.onTrack});
  final String language;
  final VoidCallback onSignIn, onAnonymous, onTrack;
  String c(String en, String hi, String mr) =>
      citizenCopy(language, en, hi, mr);
  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final wide = box.maxWidth >= 840;
        final copy = Padding(
            padding: EdgeInsets.all(wide ? 40 : 24),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const Icon(Icons.location_on_outlined,
                    color: Color(0xFFF3CB76), size: 17),
                const SizedBox(width: 7),
                Expanded(
                    child: Text(
                        c(
                            'NANDED · CITIZEN GRIEVANCE PORTAL',
                            'नांदेड़ · नागरिक शिकायत पोर्टल',
                            'नांदेड · नागरिक तक्रार पोर्टल'),
                        style: const TextStyle(
                            color: Color(0xFFF3CB76),
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 1)))
              ]),
              const SizedBox(height: 22),
              Text(
                  c(
                      'Your voice.\nA better Nanded.',
                      'आपकी आवाज़।\nबेहतर नांदेड़।',
                      'तुमचा आवाज.\nअधिक सुंदर नांदेड.'),
                  style: Theme.of(context).textTheme.headlineLarge?.copyWith(
                      color: Colors.white,
                      fontSize: wide ? 49 : 35,
                      letterSpacing: language == 'en' ? -.8 : 0,
                      height: 1.12,
                      fontWeight: FontWeight.w700)),
              const SizedBox(height: 18),
              Text(
                  c(
                      'Report a civic problem in your neighbourhood. Share its location and photos, review your details, and follow the department’s response — all in one place.',
                      'अपने मोहल्ले की समस्या बताएँ। स्थान और तस्वीरें जोड़ें, विवरण जाँचें और संबंधित विभाग की कार्रवाई की प्रगति एक ही जगह देखें।',
                      'आपल्या परिसरातील नागरी समस्या कळवा. ठिकाण व फोटो जोडा, तपशील तपासा आणि संबंधित विभागाच्या कार्यवाहीची प्रगती एकाच ठिकाणी पाहा.'),
                  style: const TextStyle(
                      color: Color(0xFFDCF1EA), fontSize: 16, height: 1.6)),
              const SizedBox(height: 26),
              SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                      key: const Key('citizen-sign-in'),
                      onPressed: onSignIn,
                      style: FilledButton.styleFrom(
                          backgroundColor: const Color(0xFFF3CB76),
                          foregroundColor: AppColors.shield,
                          minimumSize: const Size.fromHeight(56),
                          padding: const EdgeInsets.symmetric(
                              horizontal: 20, vertical: 19),
                          shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14))),
                      icon: const Icon(Icons.arrow_forward_rounded),
                      label: Text(
                          c(
                              'Sign in & file a grievance',
                              'साइन इन करके शिकायत दर्ज करें',
                              'साइन इन करून तक्रार नोंदवा'),
                          textAlign: TextAlign.center,
                          style:
                              const TextStyle(fontWeight: FontWeight.w700)))),
              const SizedBox(height: 12),
              SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                      key: const Key('continue-anonymously'),
                      onPressed: onAnonymous,
                      style: OutlinedButton.styleFrom(
                          foregroundColor: Colors.white,
                          minimumSize: const Size.fromHeight(56),
                          padding: const EdgeInsets.symmetric(
                              horizontal: 16, vertical: 18),
                          side: const BorderSide(color: Color(0xFF91B7AA)),
                          shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14))),
                      icon: const Icon(Icons.shield_outlined, size: 20),
                      label: Text(
                          c('File anonymously', 'गुमनाम शिकायत दर्ज करें',
                              'निनावी तक्रार नोंदवा'),
                          textAlign: TextAlign.center))),
              const SizedBox(height: 10),
              Text(
                  c(
                      'No account needed for anonymous reports. Save your receipt to track progress.',
                      'गुमनाम शिकायत के लिए खाता ज़रूरी नहीं। प्रगति देखने के लिए रसीद सहेजें।',
                      'निनावी तक्रारीसाठी खाते आवश्यक नाही. प्रगती पाहण्यासाठी पावती जतन करा.'),
                  style: const TextStyle(
                      color: Color(0xFFC1DAD2), fontSize: 12, height: 1.5)),
              const SizedBox(height: 20),
              OutlinedButton(
                key: const Key('track-grievance-cta'),
                onPressed: onTrack,
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  backgroundColor: Colors.white.withValues(alpha: .06),
                  side: BorderSide(color: Colors.white.withValues(alpha: .3)),
                  padding: const EdgeInsets.all(16),
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(14)),
                ),
                child: Row(children: [
                  const Icon(Icons.timeline_rounded,
                      size: 24, color: Color(0xFFF3CB76)),
                  const SizedBox(width: 12),
                  Expanded(
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                        Text(
                            c(
                                'Track your grievance',
                                'अपनी शिकायत की प्रगति देखें',
                                'आपल्या तक्रारीची प्रगती पाहा'),
                            style: const TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 15)),
                        const SizedBox(height: 4),
                        Text(
                            c(
                                'Have a grievance ID? Check its latest status.',
                                'शिकायत ID से ताज़ा स्थिति देखें।',
                                'तक्रार क्रमांकाने ताजी स्थिती पाहा.'),
                            style: const TextStyle(
                                color: Color(0xFFC1DAD2),
                                fontSize: 12,
                                height: 1.4)),
                      ])),
                  const SizedBox(width: 8),
                  const Icon(Icons.arrow_forward_rounded, size: 20),
                ]),
              ),
            ]));
        final image = Stack(fit: StackFit.expand, children: [
          Image.asset('assets/nwcmc-official-building.jpg',
              fit: BoxFit.cover,
              alignment:
                  wide ? const Alignment(0.05, 0) : const Alignment(.55, 0),
              semanticLabel: 'Nanded City Municipal Corporation office',
              frameBuilder: (_, child, frame, synchronous) =>
                  synchronous || frame != null
                      ? child
                      : Stack(fit: StackFit.passthrough, children: [
                          child,
                          const Positioned.fill(
                              child: LoadingSkeleton(animate: true))
                        ])),
          const DecoratedBox(
              decoration: BoxDecoration(
                  gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [Colors.transparent, Color(0xD9102F2C)]))),
          Positioned(
              left: 22,
              right: 22,
              bottom: 22,
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.account_balance_outlined,
                        color: Color(0xFFF3CB76), size: 25),
                    const SizedBox(height: 10),
                    Text(
                        '${municipalName(language)}\n${municipalSubtitle(language)}',
                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 20,
                            fontWeight: FontWeight.w700,
                            height: 1.3)),
                    const SizedBox(height: 5),
                    Text(
                        c(
                            'Working together for our city.',
                            'अपने शहर के लिए, साथ मिलकर।',
                            'आपल्या शहरासाठी, एकत्र.'),
                        style: const TextStyle(
                            color: Color(0xFFDCF1EA), fontSize: 13))
                  ]))
        ]);
        return ClipRRect(
            borderRadius: BorderRadius.circular(24),
            child: ColoredBox(
                color: AppColors.shield,
                child: wide
                    ? IntrinsicHeight(
                        child: Row(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                            Expanded(flex: 6, child: copy),
                            Expanded(flex: 5, child: image)
                          ]))
                    : Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                            copy,
                            SizedBox(height: 210, child: image)
                          ])));
      });
}

class CitizenJourney extends StatelessWidget {
  const CitizenJourney({super.key, required this.language});
  final String language;
  String c(String en, String hi, String mr) =>
      citizenCopy(language, en, hi, mr);
  @override
  Widget build(BuildContext context) =>
      Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const SizedBox(height: 36),
        Text(
            c(
                'One report. A clear path forward.',
                'एक शिकायत। समाधान की स्पष्ट राह।',
                'एक तक्रार. निराकरणाची स्पष्ट वाट.'),
            style: Theme.of(context)
                .textTheme
                .headlineSmall
                ?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 10),
        Text(
            c(
                'Know what happens next, and where your voice matters.',
                'अगला कदम जानें और हर चरण में अपनी बात रखें।',
                'पुढचा टप्पा जाणून घ्या आणि प्रत्येक टप्प्यावर सहभागी व्हा.'),
            style: const TextStyle(color: AppColors.muted, height: 1.5)),
        const SizedBox(height: 20),
        LayoutBuilder(builder: (context, box) {
          final columns = box.maxWidth >= 900
              ? 5
              : box.maxWidth >= 600
                  ? 2
                  : 1;
          final items = [
            (
              Icons.edit_location_alt_outlined,
              c('Report', 'शिकायत', 'तक्रार'),
              c(
                  'Describe the issue, location and photos.',
                  'समस्या, स्थान और तस्वीरें दें।',
                  'समस्या, ठिकाण आणि फोटो द्या.')
            ),
            (
              Icons.fact_check_outlined,
              c('Review', 'समीक्षा', 'तपासा'),
              c(
                  'Edit your details, then confirm submission.',
                  'विवरण बदलें, फिर शिकायत की पुष्टि करें।',
                  'तपशील बदला व नोंदणीची पुष्टी करा.')
            ),
            (
              Icons.account_tree_outlined,
              c('Assign', 'विभाग', 'विभाग'),
              c(
                  'The issue reaches the responsible department.',
                  'शिकायत संबंधित विभाग तक पहुँचती है।',
                  'तक्रार संबंधित विभागाकडे पोहोचते.')
            ),
            (
              Icons.engineering_outlined,
              c('Action', 'कार्रवाई', 'कार्यवाही'),
              c(
                  'Officers assess it and teams carry out the work.',
                  'अधिकारी जाँचते हैं और टीम काम करती है।',
                  'अधिकारी तपासतात व पथके काम करतात.')
            ),
            (
              Icons.verified_outlined,
              c('Verify', 'पुष्टि', 'पुष्टी'),
              c(
                  'Track the result. Confirm the fix or dispute it.',
                  'परिणाम देखें। समाधान की पुष्टि या आपत्ति करें।',
                  'निकाल पाहा. निराकरणाची पुष्टी करा किंवा आक्षेप नोंदवा.')
            ),
          ];
          return EqualHeightGrid(
            columns: columns,
            spacing: 12,
            runSpacing: 12,
            children: [
              for (var i = 0; i < items.length; i++)
                Container(
                    key: ValueKey('journey-card-$i'),
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                        color: AppColors.surface,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: AppColors.border)),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Icon(items[i].$1, color: AppColors.indigoDeep),
                            const Spacer(),
                            Text('0${i + 1}',
                                style: const TextStyle(
                                    color: AppColors.muted, fontSize: 12))
                          ]),
                          const SizedBox(height: 16),
                          Text(items[i].$2,
                              style: const TextStyle(
                                  fontWeight: FontWeight.w700, fontSize: 17)),
                          const SizedBox(height: 8),
                          Text(items[i].$3,
                              style: const TextStyle(
                                  color: AppColors.muted, height: 1.5))
                        ])),
            ],
          );
        }),
        const SizedBox(height: 32),
        Text(
            c('Stay connected, your way.', 'अपनी सुविधा से जुड़े रहें।',
                'तुमच्या सोयीने संपर्कात राहा.'),
            style: Theme.of(context)
                .textTheme
                .titleLarge
                ?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 16),
        for (final item in [
          (
            Icons.chat_bubble_outline,
            'ChatGPT',
            c(
                'Connect Nivaran MCP in a supported ChatGPT account to file and track grievances. Connection setup is required.',
                'समर्थित ChatGPT खाते में Nivaran MCP जोड़कर शिकायत दर्ज करें और प्रगति देखें। कनेक्शन सेटअप आवश्यक है।',
                'समर्थित ChatGPT खात्यात Nivaran MCP जोडून तक्रार नोंदवा व प्रगती पाहा. जोडणी आवश्यक आहे.')
          ),
          (
            Icons.send_outlined,
            c('Telegram bot', 'Telegram बॉट', 'Telegram बॉट'),
            c(
                'You can also report civic issues through the Nivaran Telegram bot. Keep your grievance ID to follow progress.',
                'Nivaran Telegram बॉट से भी नागरिक समस्याएँ दर्ज कर सकते हैं। प्रगति देखने के लिए शिकायत ID सहेजें।',
                'Nivaran Telegram बॉटद्वारेही नागरी समस्या नोंदवू शकता. प्रगती पाहण्यासाठी तक्रार क्रमांक जतन करा.')
          ),
          (
            Icons.mark_email_read_outlined,
            c('Email updates', 'ईमेल अपडेट', 'ईमेल अपडेट'),
            c(
                'Sign in and verify your email to receive status and resolution updates for account-linked grievances. Anonymous reports use receipt tracking.',
                'खाते से जुड़ी शिकायतों की स्थिति और समाधान के ईमेल पाने के लिए साइन इन करके ईमेल सत्यापित करें। गुमनाम शिकायत रसीद से ट्रैक करें।',
                'खात्याशी जोडलेल्या तक्रारींची स्थिती व निराकरणाचे ईमेल मिळवण्यासाठी साइन इन करून ईमेल पडताळा. निनावी तक्रार पावतीने पाहा.')
          ),
        ])
          Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                      color: AppColors.indigoSoft,
                      borderRadius: BorderRadius.circular(14)),
                  child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(item.$1, color: AppColors.indigoDeep),
                        const SizedBox(width: 14),
                        Expanded(
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                              Text(item.$2,
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700)),
                              const SizedBox(height: 5),
                              Text(item.$3,
                                  style: const TextStyle(
                                      color: AppColors.muted, height: 1.5))
                            ]))
                      ]))),
      ]);
}
