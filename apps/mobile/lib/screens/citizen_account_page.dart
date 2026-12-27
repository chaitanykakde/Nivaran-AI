import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../state/intake_controller.dart';
import '../theme.dart';

class CitizenAccountPage extends StatefulWidget {
  const CitizenAccountPage(
      {super.key, required this.controller, this.onAnonymous});

  final IntakeController controller;
  final VoidCallback? onAnonymous;

  @override
  State<CitizenAccountPage> createState() => _CitizenAccountPageState();
}

class _CitizenAccountPageState extends State<CitizenAccountPage> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  late Future<List<Map<String, dynamic>>> _cases;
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
    _cases = controller.isSignedIn ? _loadCases() : Future.value([]);
  }

  @override
  void dispose() {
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
      );
    }
    return SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: ListView(
            padding: const EdgeInsets.all(24),
            children: [
              Material(
                color: Theme.of(context).colorScheme.surface,
                elevation: 2,
                shadowColor: Colors.indigo.withValues(alpha: .08),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(24),
                  side: BorderSide(
                      color: Theme.of(context).colorScheme.outlineVariant),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(t('myCases'),
                          style: Theme.of(context).textTheme.headlineSmall),
                      const SizedBox(height: 16),
                      if (true) ...[
                        Text(controller.citizenEmail!),
                        const SizedBox(height: 12),
                        Text(t('emailUpdatesHelp')),
                        OutlinedButton.icon(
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
                                      ScaffoldMessenger.of(context)
                                          .showSnackBar(SnackBar(
                                              content:
                                                  Text(t('verificationSent'))));
                                    }
                                  } on ApiException catch (error) {
                                    if (mounted) {
                                      setState(() => _error = error.message);
                                    }
                                  } finally {
                                    if (mounted) setState(() => _busy = false);
                                  }
                                },
                          icon: const Icon(Icons.mark_email_read_outlined),
                          label: Text(t('verifyEmail')),
                        ),
                        Wrap(
                          children: [
                            TextButton(
                                onPressed: _busy ? null : _claim,
                                child: Text(t('linkCase'))),
                            TextButton(
                              onPressed: _busy ? null : _refreshCases,
                              child: Text(t('refreshCases')),
                            ),
                            TextButton(
                              onPressed: _busy ||
                                      controller.busy ||
                                      controller.locating ||
                                      controller.uploadingPhotos ||
                                      controller.trackBusy
                                  ? null
                                  : () async {
                                      await controller.signOut();
                                      if (mounted) {
                                        setState(() => _error = null);
                                      }
                                    },
                              child: Text(t('signOut')),
                            ),
                          ],
                        ),
                        FutureBuilder<List<Map<String, dynamic>>>(
                          future: _cases,
                          builder: (context, snapshot) {
                            if (snapshot.connectionState ==
                                ConnectionState.waiting) {
                              return const LinearProgressIndicator();
                            }
                            if (snapshot.hasError) {
                              final error = snapshot.error;
                              return Text(error is ApiException
                                  ? error.message
                                  : t('networkError'));
                            }
                            final cases = snapshot.data ?? [];
                            if (cases.isEmpty) return Text(t('noCases'));
                            bool disputed(Map<String, dynamic> item) =>
                                item['status'] == 'DISPUTED' ||
                                item['status'] == 'REOPENED' ||
                                (item['dispute_count'] as int? ?? 0) > 0 &&
                                    !['CLOSED', 'RESOLVED']
                                        .contains(item['status']);
                            return Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                if (cases.any(disputed)) ...[
                                  Text(t('openDisputes'),
                                      style: Theme.of(context)
                                          .textTheme
                                          .titleMedium),
                                  for (final item in cases.where(disputed))
                                    _caseTile(item),
                                ],
                                Text(t('caseHistory'),
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium),
                                for (final item
                                    in cases.where((item) => !disputed(item)))
                                  _caseTile(item),
                              ],
                            );
                          },
                        ),
                      ],
                      if (_busy) const LinearProgressIndicator(),
                      if (_error case final error?)
                        Text(error,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                    ],
                  ),
                ),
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
    return ListTile(
      contentPadding: EdgeInsets.zero,
      title: Text(item['scrubbed_summary'] as String? ?? id,
          maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text('$id · ${controller.t('stage_$stage')}'),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => controller.openTracking(id),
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
        child: Center(
          child: SingleChildScrollView(
            padding: EdgeInsets.symmetric(
                horizontal: wide ? 48 : 20, vertical: 32),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // ── Brand header ──────────────────────────────────────────
                  Row(children: [
                    Image.asset('assets/nwcmc-emblem.png',
                        width: 36, height: 50, cacheWidth: 100,
                        semanticLabel: 'Nanded City Municipal Corporation emblem'),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(_civic(lang, 'Nanded', 'नांदेड़', 'नांदेड'),
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.ink)),
                          Text(
                              _civic(lang, 'City Municipal Corporation',
                                  'शहर महानगरपालिका', 'शहर महानगरपालिका'),
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 12, color: AppColors.muted)),
                        ],
                      ),
                    ),
                  ]),
                  const SizedBox(height: 36),
                  // ── Hero accent strip ─────────────────────────────────────
                  ClipRRect(
                    borderRadius: const BorderRadius.only(
                        topLeft: Radius.circular(20),
                        topRight: Radius.circular(20)),
                    child: Container(
                      color: AppColors.shield,
                      padding: const EdgeInsets.fromLTRB(28, 28, 28, 28),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: const Color(0xFF1E5247),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: const Icon(Icons.shield_outlined,
                                color: Color(0xFFF3CB76), size: 26),
                          ),
                          const SizedBox(height: 18),
                          Text(
                              _civic(lang, 'Your voice.\nA better Nanded.',
                                  'आपकी आवाज़।\nबेहतर नांदेड़।',
                                  'तुमची आवाज.\nबेहतर नांदेड.'),
                              style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 24,
                                  fontWeight: FontWeight.w700,
                                  height: 1.25)),
                          const SizedBox(height: 10),
                          Text(
                              _civic(
                                  lang,
                                  'Sign in to track your grievances and receive status updates.',
                                  'अपनी शिकायतें ट्रैक करने और स्टेटस अपडेट पाने के लिए साइन इन करें।',
                                  'तक्रारी ट्रॅक करण्यासाठी व अपडेट मिळवण्यासाठी साइन इन करा.'),
                              style: const TextStyle(
                                  color: Color(0xFFB2D4CA),
                                  fontSize: 14,
                                  height: 1.5)),
                        ],
                      ),
                    ),
                  ),
                  // ── Form card ─────────────────────────────────────────────
                  Container(
                    decoration: BoxDecoration(
                      color: AppColors.surface,
                      borderRadius: const BorderRadius.only(
                          bottomLeft: Radius.circular(20),
                          bottomRight: Radius.circular(20)),
                      border: Border.all(color: AppColors.border),
                    ),
                    padding: const EdgeInsets.fromLTRB(28, 28, 28, 24),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // Email
                        Text(t('email'),
                            style: const TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                                color: AppColors.ink)),
                        const SizedBox(height: 8),
                        TextField(
                          controller: widget.emailCtrl,
                          keyboardType: TextInputType.emailAddress,
                          autofillHints: const [AutofillHints.email],
                          decoration: InputDecoration(
                            hintText: 'you@example.com',
                            prefixIcon: const Icon(Icons.mail_outline,
                                color: AppColors.muted, size: 20),
                            border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide:
                                    const BorderSide(color: AppColors.border)),
                            enabledBorder: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide:
                                    const BorderSide(color: AppColors.border)),
                            focusedBorder: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide: const BorderSide(
                                    color: AppColors.indigo, width: 2)),
                          ),
                        ),
                        const SizedBox(height: 20),
                        // Password
                        Text(t('password'),
                            style: const TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                                color: AppColors.ink)),
                        const SizedBox(height: 8),
                        TextField(
                          controller: widget.passwordCtrl,
                          obscureText: _obscure,
                          autofillHints: const [AutofillHints.password],
                          decoration: InputDecoration(
                            prefixIcon: const Icon(Icons.lock_outline,
                                color: AppColors.muted, size: 20),
                            suffixIcon: IconButton(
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
                            border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide:
                                    const BorderSide(color: AppColors.border)),
                            enabledBorder: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide:
                                    const BorderSide(color: AppColors.border)),
                            focusedBorder: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(14),
                                borderSide: const BorderSide(
                                    color: AppColors.indigo, width: 2)),
                          ),
                        ),
                        if (widget.error != null) ...[
                          const SizedBox(height: 14),
                          Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: const Color(0xFFFEE2E2),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: const Color(0xFFFCA5A5)),
                            ),
                            child: Row(children: [
                              const Icon(Icons.error_outline,
                                  color: AppColors.rose, size: 18),
                              const SizedBox(width: 8),
                              Expanded(
                                  child: Text(widget.error!,
                                      style: const TextStyle(
                                          color: AppColors.rose, fontSize: 13))),
                            ]),
                          ),
                        ],
                        const SizedBox(height: 24),
                        // Primary CTA
                        FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: AppColors.indigoDeep,
                            foregroundColor: Colors.white,
                            minimumSize: const Size.fromHeight(52),
                            shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(14)),
                          ),
                          onPressed: widget.busy ? null : widget.onSignIn,
                          child: widget.busy
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: Colors.white))
                              : Text(t('signIn'),
                                  style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700)),
                        ),
                        const SizedBox(height: 12),
                        OutlinedButton(
                          style: OutlinedButton.styleFrom(
                            foregroundColor: AppColors.indigoDeep,
                            minimumSize: const Size.fromHeight(52),
                            side: const BorderSide(color: AppColors.indigo),
                            shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(14)),
                          ),
                          onPressed: widget.busy ? null : widget.onCreateAccount,
                          child: Text(t('createAccount'),
                              style: const TextStyle(
                                  fontSize: 15, fontWeight: FontWeight.w600)),
                        ),
                        const SizedBox(height: 8),
                        // Divider
                        Row(children: [
                          const Expanded(
                              child: Divider(color: AppColors.border)),
                          Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 12),
                            child: Text(
                                _civic(lang, 'or', 'या', 'किंवा'),
                                style: const TextStyle(
                                    color: AppColors.muted, fontSize: 13)),
                          ),
                          const Expanded(
                              child: Divider(color: AppColors.border)),
                        ]),
                        const SizedBox(height: 8),
                        TextButton(
                          style: TextButton.styleFrom(
                            foregroundColor: AppColors.muted,
                            minimumSize: const Size.fromHeight(44),
                          ),
                          onPressed:
                              widget.busy ? null : widget.onAnonymous,
                          child: Text(
                              _civic(lang, 'Continue anonymously',
                                  'गुमनाम रूप से जारी रखें', 'निनावी पुढे जा'),
                              style: const TextStyle(fontSize: 14)),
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
