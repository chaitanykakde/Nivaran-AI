import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

class CitizenAccountPage extends StatefulWidget {
  const CitizenAccountPage(
      {super.key, required this.controller, this.onAnonymous, this.onAbout});

  final IntakeController controller;
  final VoidCallback? onAnonymous;
  final VoidCallback? onAbout;

  @override
  State<CitizenAccountPage> createState() => _CitizenAccountPageState();
}

class _CitizenAccountPageState extends State<CitizenAccountPage> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  late Future<List<Map<String, dynamic>>> _cases;
  String? _casesEmail;
  bool _busy = false;
  String? _error;

  IntakeController get controller => widget.controller;

  @override
  void initState() {
    super.initState();
    final host = Uri.tryParse(controller.accountApi?.baseUrl ?? '')?.host;
    if ((!kReleaseMode || const bool.fromEnvironment('NIVARAN_LOCAL_DEMO')) &&
        (host == '127.0.0.1' || host == 'localhost') &&
        (!kIsWeb || const {'127.0.0.1', 'localhost'}.contains(Uri.base.host))) {
      _email.text = 'citizen@example.test';
      _password.text = 'NivaranTest123';
    }
    // Testing only: set by the build, empty when demo logins are off.
    const demoEmail = String.fromEnvironment('NIVARAN_DEMO_EMAIL');
    if (demoEmail.isNotEmpty) {
      _email.text = demoEmail;
      _password.text = const String.fromEnvironment('NIVARAN_DEMO_PASSWORD');
    }
    _casesEmail = controller.citizenEmail;
    _cases = controller.isSignedIn ? _loadCases() : Future.value([]);
    controller.addListener(_syncSignedInCases);
  }

  void _syncSignedInCases() {
    if (!mounted) return;
    final email = controller.isSignedIn ? controller.citizenEmail : null;
    if (email == _casesEmail) return;
    _casesEmail = email;
    setState(() {
      _cases = email == null ? Future.value([]) : _loadCases();
    });
  }

  @override
  void dispose() {
    controller.removeListener(_syncSignedInCases);
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<List<Map<String, dynamic>>> _loadCases() async {
    final email = controller.citizenEmail;
    final cases = await controller.accountApi!.myCases();
    if (email == controller.citizenEmail) {
      controller.ownedCaseIds
        ..clear()
        ..addAll(cases.map((item) => item['grievance_id'] as String));
      controller.openEmailCaseIfOwned();
    }
    return cases;
  }

  void _refreshCases() {
    final cases = _loadCases();
    setState(() {
      _casesEmail = controller.citizenEmail;
      _cases = cases;
    });
  }

  Future<void> _signIn({required bool create}) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await controller.signIn(_email.text.trim(), _password.text,
          create: create);
      if (!mounted) return;
      _password.clear();
      _refreshCases();
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) setState(() => _error = controller.t('networkError'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _claim() async {
    final credentials = await showDialog<(String, String)>(
      context: context,
      builder: (_) => _ClaimDialog(controller: controller),
    );
    if (credentials == null || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await controller.accountApi!.claimCase(credentials.$1, credentials.$2);
      if (mounted) _refreshCases();
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = controller.t;
    if (!controller.isSignedIn) {
      return _SignInView(
        controller: controller,
        emailCtrl: _email,
        passwordCtrl: _password,
        busy: _busy,
        error: _error,
        onSignIn: () => _signIn(create: false),
        onCreateAccount: () => _signIn(create: true),
        onAnonymous: widget.onAnonymous ?? () => controller.selectTab(0),
        onAbout: widget.onAbout,
      );
    }
    return SafeArea(
      bottom: false,
      child: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
            children: [
              Text(t('myCases'),
                  style: const TextStyle(
                      fontSize: 28,
                      height: 1.1,
                      fontWeight: FontWeight.w700,
                      color: AppColors.ink)),
              const SizedBox(height: 6),
              Text(controller.citizenEmail!,
                  style: const TextStyle(fontSize: 14, color: AppColors.muted)),
              const SizedBox(height: 18),
              Container(
                padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(color: const Color(0xFFE4E9E1)),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        t('anonymousReport'),
                        style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: AppColors.ink),
                      ),
                    ),
                    Switch(
                      key: const Key('anonymous-report-toggle'),
                      value: controller.isAnonymousReport,
                      onChanged: controller.busy || controller.draftId != null
                          ? null
                          : controller.setAnonymousReport,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 14),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(color: const Color(0xFFE4E9E1)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(t('emailUpdatesHelp'),
                        style: const TextStyle(
                            fontSize: 13, height: 1.45, color: AppColors.muted)),
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                      style: OutlinedButton.styleFrom(
                        foregroundColor: AppColors.indigoDeep,
                        minimumSize: const Size.fromHeight(46),
                        side: const BorderSide(color: Color(0xFFD5E0D6)),
                        shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14)),
                      ),
                      onPressed: _busy
                          ? null
                          : () async {
                              setState(() {
                                _busy = true;
                                _error = null;
                              });
                              try {
                                await controller.accountApi!
                                    .requestVerification();
                                if (context.mounted) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                          content: Text(t('verificationSent'))));
                                }
                              } on ApiException catch (error) {
                                if (mounted) {
                                  setState(() => _error = error.message);
                                }
                              } finally {
                                if (mounted) setState(() => _busy = false);
                              }
                            },
                      icon: const Icon(Icons.mark_email_read_outlined, size: 18),
                      label: Text(t('verifyEmail')),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: _AccountAction(
                      icon: Icons.link_rounded,
                      label: t('linkCase'),
                      onTap: _busy ? null : _claim,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: _AccountAction(
                      icon: Icons.refresh_rounded,
                      label: t('refreshCases'),
                      onTap: _busy ? null : _refreshCases,
                    ),
                  ),
                ],
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                  onPressed: _busy ||
                          controller.busy ||
                          controller.locating ||
                          controller.uploadingPhotos ||
                          controller.trackBusy
                      ? null
                      : () async {
                          await controller.signOut();
                          if (mounted) setState(() => _error = null);
                        },
                  child: Text(t('signOut')),
                ),
              ),
              if (widget.onAbout != null)
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    key: const Key('about-button'),
                    onPressed: widget.onAbout,
                    icon: const Icon(Icons.info_outline, size: 18),
                    label: Text(t('about')),
                  ),
                ),
              if (_busy) const LinearProgressIndicator(),
              if (_error case final error?)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(error,
                      style: const TextStyle(color: AppColors.rose, fontSize: 13)),
                ),
              FutureBuilder<List<Map<String, dynamic>>>(
                future: _cases,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Padding(
                      padding: EdgeInsets.only(top: 8),
                      child: LinearProgressIndicator(),
                    );
                  }
                  if (snapshot.hasError) {
                    final error = snapshot.error;
                    return Text(error is ApiException
                        ? error.message
                        : t('networkError'));
                  }
                  final cases = snapshot.data ?? [];
                  if (cases.isEmpty) {
                    return Container(
                      width: double.infinity,
                      padding: const EdgeInsets.fromLTRB(18, 22, 18, 22),
                      decoration: BoxDecoration(
                        color: AppColors.surface,
                        borderRadius: BorderRadius.circular(22),
                        border: Border.all(color: const Color(0xFFE4E9E1)),
                      ),
                      child: Column(
                        children: [
                          Container(
                            width: 44,
                            height: 44,
                            decoration: const BoxDecoration(
                              color: AppColors.indigoSoft,
                              shape: BoxShape.circle,
                            ),
                            child: const Icon(Icons.folder_open_outlined,
                                color: AppColors.indigoDeep),
                          ),
                          const SizedBox(height: 12),
                          Text(t('noCases'),
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                  fontSize: 14,
                                  height: 1.4,
                                  color: AppColors.muted)),
                        ],
                      ),
                    );
                  }
                  bool disputed(Map<String, dynamic> item) =>
                      item['status'] == 'DISPUTED' ||
                      item['status'] == 'REOPENED' ||
                      (item['dispute_count'] as int? ?? 0) > 0 &&
                          !['CLOSED', 'RESOLVED'].contains(item['status']);
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (cases.any(disputed)) ...[
                        Text(t('openDisputes'),
                            style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w700,
                                color: AppColors.ink)),
                        const SizedBox(height: 8),
                        for (final item in cases.where(disputed)) _caseTile(item),
                        const SizedBox(height: 8),
                      ],
                      Text(t('caseHistory'),
                          style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w700,
                              color: AppColors.ink)),
                      const SizedBox(height: 8),
                      for (final item in cases.where((item) => !disputed(item)))
                        _caseTile(item),
                    ],
                  );
                },
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _caseTile(Map<String, dynamic> item) {
    final id = item['grievance_id'] as String;
    final status = item['status'] as String;
    final stage = switch (status) {
      'CLOSED' => 'closed',
      'RESOLVED' ||
      'RESOLVED_PENDING_ACK' ||
      'PARTIALLY_RESOLVED' =>
        'confirmation',
      'DISPUTED' || 'REOPENED' => 'reopened',
      'WAITING_ON_DEPT' => 'assigned',
      'IN_REVIEW' => 'officer_review',
      _ => 'submitted',
    };
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        color: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: Color(0xFFE4E9E1)),
        ),
        child: ListTile(
          contentPadding: const EdgeInsets.fromLTRB(14, 4, 8, 4),
          title: Text(item['scrubbed_summary'] as String? ?? id,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w600)),
          subtitle: Text('$id · ${controller.t('stage_$stage')}'),
          trailing: const Icon(Icons.chevron_right, color: AppColors.muted),
          onTap: () => controller.openTracking(id),
        ),
      ),
    );
  }
}

class _AccountAction extends StatelessWidget {
  const _AccountAction({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: Color(0xFFE4E9E1)),
      ),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
          child: Column(
            children: [
              Icon(icon, size: 18, color: AppColors.indigoDeep),
              const SizedBox(height: 6),
              Text(label,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                      fontSize: 12,
                      height: 1.25,
                      fontWeight: FontWeight.w600,
                      color: AppColors.ink)),
            ],
          ),
        ),
      ),
    );
  }
}

// ─── Branded Sign-In view ────────────────────────────────────────────────────

class _SignInView extends StatefulWidget {
  const _SignInView({
    required this.controller,
    required this.emailCtrl,
    required this.passwordCtrl,
    required this.busy,
    required this.onSignIn,
    required this.onCreateAccount,
    required this.onAnonymous,
    this.onAbout,
    this.error,
  });

  final IntakeController controller;
  final TextEditingController emailCtrl;
  final TextEditingController passwordCtrl;
  final bool busy;
  final String? error;
  final VoidCallback onSignIn;
  final VoidCallback onCreateAccount;
  final VoidCallback onAnonymous;
  final VoidCallback? onAbout;

  @override
  State<_SignInView> createState() => _SignInViewState();
}

class _SignInViewState extends State<_SignInView> {
  bool _obscure = true;

  @override
  Widget build(BuildContext context) {
    final t = widget.controller.t;
    final lang = widget.controller.languageCode;
    final wide = MediaQuery.sizeOf(context).width >= 600;
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        bottom: false,
        child: Center(
          child: SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(wide ? 48 : 20, 12, wide ? 48 : 20, 20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(children: [
                    Image.asset('assets/nwcmc-emblem.png',
                        width: 28,
                        height: 38,
                        cacheWidth: 100,
                        semanticLabel:
                            'Nanded City Municipal Corporation emblem'),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(_civic(lang, 'Nanded', 'नांदेड़', 'नांदेड'),
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 14,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.ink)),
                          Text(
                              _civic(lang, 'City Municipal Corporation',
                                  'शहर महानगरपालिका', 'शहर महानगरपालिका'),
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 11, color: AppColors.muted)),
                        ],
                      ),
                    ),
                  ]),
                  const SizedBox(height: 28),
                  Text(t('signIn'),
                      style: const TextStyle(
                          fontSize: 28,
                          height: 1.1,
                          fontWeight: FontWeight.w700,
                          color: AppColors.ink)),
                  const SizedBox(height: 8),
                  Text(t('accountHelp'),
                      style: const TextStyle(
                          fontSize: 14, height: 1.45, color: AppColors.muted)),
                  const SizedBox(height: 22),
                  Container(
                    padding: const EdgeInsets.fromLTRB(16, 18, 16, 12),
                    decoration: BoxDecoration(
                      color: AppColors.surface,
                      borderRadius: BorderRadius.circular(22),
                      border: Border.all(color: const Color(0xFFE4E9E1)),
                      boxShadow: const [
                        BoxShadow(
                          color: Color(0x0F0F241C),
                          blurRadius: 24,
                          offset: Offset(0, 8),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(t('email'),
                            style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: AppColors.muted)),
                        const SizedBox(height: 6),
                        TextField(
                          controller: widget.emailCtrl,
                          keyboardType: TextInputType.emailAddress,
                          autofillHints: const [AutofillHints.email],
                          decoration: _fieldDecoration(
                            hint: 'you@example.com',
                            icon: Icons.mail_outline,
                          ),
                        ),
                        const SizedBox(height: 14),
                        Text(t('password'),
                            style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: AppColors.muted)),
                        const SizedBox(height: 6),
                        TextField(
                          controller: widget.passwordCtrl,
                          obscureText: _obscure,
                          autofillHints: const [AutofillHints.password],
                          decoration: _fieldDecoration(
                            icon: Icons.lock_outline,
                            suffix: IconButton(
                              icon: Icon(
                                _obscure
                                    ? Icons.visibility_off_outlined
                                    : Icons.visibility_outlined,
                                color: AppColors.muted,
                                size: 20,
                              ),
                              onPressed: () =>
                                  setState(() => _obscure = !_obscure),
                            ),
                          ),
                        ),
                        if (widget.error != null) ...[
                          const SizedBox(height: 12),
                          Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: AppColors.roseSoft,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Row(children: [
                              const Icon(Icons.error_outline,
                                  color: AppColors.rose, size: 18),
                              const SizedBox(width: 8),
                              Expanded(
                                  child: Text(widget.error!,
                                      style: const TextStyle(
                                          color: AppColors.rose,
                                          fontSize: 13))),
                            ]),
                          ),
                        ],
                        const SizedBox(height: 18),
                        FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: AppColors.indigoDeep,
                            foregroundColor: Colors.white,
                            minimumSize: const Size.fromHeight(50),
                            shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(16)),
                          ),
                          onPressed: widget.busy ? null : widget.onSignIn,
                          child: widget.busy
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(
                                      strokeWidth: 2, color: Colors.white))
                              : Text(t('signIn'),
                                  style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700)),
                        ),
                        TextButton(
                          onPressed:
                              widget.busy ? null : widget.onCreateAccount,
                          child: Text(t('createAccount'),
                              style: const TextStyle(
                                  fontSize: 14, fontWeight: FontWeight.w600)),
                        ),
                        TextButton(
                          onPressed: widget.busy ? null : widget.onAnonymous,
                          child: Text(t('continueAnonymously'),
                              style: const TextStyle(
                                  fontSize: 13, color: AppColors.muted)),
                        ),
                        if (widget.onAbout != null)
                          TextButton(
                            key: const Key('about-button'),
                            onPressed: widget.busy ? null : widget.onAbout,
                            child: Text(t('about'),
                                style: const TextStyle(
                                    fontSize: 13, color: AppColors.muted)),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  InputDecoration _fieldDecoration({
    String? hint,
    required IconData icon,
    Widget? suffix,
  }) {
    final radius = BorderRadius.circular(16);
    return InputDecoration(
      hintText: hint,
      prefixIcon: Icon(icon, color: AppColors.muted, size: 20),
      suffixIcon: suffix,
      filled: true,
      fillColor: AppColors.canvas,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      border: OutlineInputBorder(
          borderRadius: radius, borderSide: BorderSide.none),
      enabledBorder: OutlineInputBorder(
          borderRadius: radius,
          borderSide: const BorderSide(color: Color(0xFFE4E9E1))),
      focusedBorder: OutlineInputBorder(
          borderRadius: radius,
          borderSide: const BorderSide(color: AppColors.indigo, width: 1.4)),
    );
  }

  String _civic(String lang, String en, String hi, String mr) =>
      lang == 'hi' ? hi : lang == 'mr' ? mr : en;
}

// ─── Claim dialog ─────────────────────────────────────────────────────────────
class _ClaimDialog extends StatefulWidget {
  const _ClaimDialog({required this.controller});
  final IntakeController controller;

  @override
  State<_ClaimDialog> createState() => _ClaimDialogState();
}

class _ClaimDialogState extends State<_ClaimDialog> {
  final _id = TextEditingController();
  final _receipt = TextEditingController();

  @override
  void dispose() {
    _id.dispose();
    _receipt.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.controller.t;
    return AlertDialog(
      title: Text(t('linkCase')),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
              controller: _id,
              decoration: InputDecoration(labelText: t('trackTitle'))),
          TextField(
              controller: _receipt,
              decoration: InputDecoration(labelText: t('receiptToken'))),
        ],
      ),
      actions: [
        FilledButton(
          onPressed: () {
            if (_id.text.trim().isEmpty || _receipt.text.trim().isEmpty) return;
            Navigator.pop(context, (_id.text.trim(), _receipt.text.trim()));
          },
          child: Text(t('linkCase')),
        ),
      ],
    );
  }
}
