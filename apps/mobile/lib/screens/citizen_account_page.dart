import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../state/intake_controller.dart';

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
    return SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints:
              BoxConstraints(maxWidth: controller.isSignedIn ? 720 : 540),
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
                      if (!controller.isSignedIn) ...[
                        const Align(
                            alignment: Alignment.centerLeft,
                            child: CircleAvatar(
                                radius: 26,
                                child: Icon(Icons.person_outline, size: 28))),
                        const SizedBox(height: 20),
                      ],
                      Text(t(controller.isSignedIn ? 'myCases' : 'signIn'),
                          style: Theme.of(context).textTheme.headlineSmall),
                      const SizedBox(height: 16),
                      if (!controller.isSignedIn) ...[
                        Text(t('accountHelp')),
                        const SizedBox(height: 24),
                        TextField(
                          controller: _email,
                          keyboardType: TextInputType.emailAddress,
                          autofillHints: const [AutofillHints.email],
                          decoration: InputDecoration(
                              labelText: t('email'),
                              prefixIcon: const Icon(Icons.mail_outline)),
                        ),
                        const SizedBox(height: 16),
                        TextField(
                          controller: _password,
                          obscureText: true,
                          autofillHints: const [AutofillHints.password],
                          decoration: InputDecoration(
                              labelText: t('password'),
                              prefixIcon: const Icon(Icons.lock_outline)),
                        ),
                        const SizedBox(height: 16),
                        FilledButton(
                          onPressed:
                              _busy ? null : () => _signIn(create: false),
                          child: _busy
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child:
                                      CircularProgressIndicator(strokeWidth: 2))
                              : Text(t('signIn')),
                        ),
                        const SizedBox(height: 12),
                        OutlinedButton(
                          onPressed: _busy ? null : () => _signIn(create: true),
                          child: Text(t('createAccount')),
                        ),
                        TextButton(
                          onPressed: _busy
                              ? null
                              : (widget.onAnonymous ??
                                  () => controller.selectTab(0)),
                          child: Text(t('anonymousReport')),
                        ),
                      ] else ...[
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
