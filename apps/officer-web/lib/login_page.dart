import 'package:flutter/material.dart';

import 'analytics_page.dart';
import 'api.dart';
import 'officer_home.dart';
import 'theme.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final user = TextEditingController();
  final pass = TextEditingController();
  String? error;
  bool busy = false;
  bool hide = true;

  Future<void> _login() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final data = await Api('').post('/api/officer/login', {
        'username': user.text.trim(),
        'password': pass.text,
      });
      if (!mounted) return;
      final role = data['role'] as String? ?? 'OFFICER';
      Navigator.of(context).pushReplacement(MaterialPageRoute(
        builder: (_) => role.startsWith('SUPER_ADMIN')
            ? AnalyticsPage(token: data['token'] as String, username: data['username'] as String? ?? 'superadmin')
            : OfficerHome(
                token: data['token'] as String,
                username: data['username'] as String? ?? user.text.trim(),
                departmentId: data['department_id'] as String? ?? 'district',
                role: role,
              ),
      ));
    } catch (exc) {
      final msg = exc is ApiException && (exc.status == 401 || exc.status == 403)
          ? 'Incorrect username or password.'
          : exc.toString();
      setState(() => error = msg);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 900;
    final form = _LoginCard(
      user: user,
      pass: pass,
      hide: hide,
      busy: busy,
      error: error,
      onToggleHide: () => setState(() => hide = !hide),
      onSubmit: busy ? null : _login,
    );
    if (!wide) {
      return Scaffold(
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              const _BrandPanel(compact: true),
              const SizedBox(height: 16),
              form,
            ],
          ),
        ),
      );
    }
    return Scaffold(
      body: Row(
        children: [
          const Expanded(flex: 5, child: _BrandPanel()),
          Expanded(
            flex: 4,
            child: Center(
              child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 440), child: form),
            ),
          ),
        ],
      ),
    );
  }
}

class _BrandPanel extends StatelessWidget {
  const _BrandPanel({this.compact = false});
  final bool compact;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: EdgeInsets.all(compact ? 24 : 48),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [navy, Color(0xFF0F2744), teal],
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: compact ? MainAxisAlignment.start : MainAxisAlignment.center,
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(16)),
            child: const Icon(Icons.account_balance, color: Colors.white, size: 32),
          ),
          const SizedBox(height: 20),
          const Text('Nanded Municipal Corporation', style: TextStyle(color: Colors.white70, fontWeight: FontWeight.w600)),
          const SizedBox(height: 8),
          Text(
            'Nivaran Officer &\nSuper Admin Console',
            style: TextStyle(color: Colors.white, fontSize: compact ? 28 : 40, fontWeight: FontWeight.w800, height: 1.1),
          ),
          const SizedBox(height: 16),
          const Text(
            'Review clustered incidents, sensitive tickets, SLA risk, and district analytics from one desk.',
            style: TextStyle(color: Colors.white70, height: 1.4),
          ),
          if (!compact) ...[
            const SizedBox(height: 28),
            const _Bullet('Department officers work #INC queues and case actions'),
            const _Bullet('Sensitive and disputed tickets stay on a separate lane'),
            const _Bullet('Super Admin sees read-only district analytics'),
          ],
        ],
      ),
    );
  }
}

class _Bullet extends StatelessWidget {
  const _Bullet(this.text);
  final String text;
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          const Icon(Icons.check_circle, color: Color(0xFF99F6E4), size: 18),
          const SizedBox(width: 8),
          Expanded(child: Text(text, style: const TextStyle(color: Colors.white))),
        ],
      ),
    );
  }
}

class _LoginCard extends StatelessWidget {
  const _LoginCard({
    required this.user,
    required this.pass,
    required this.hide,
    required this.busy,
    required this.error,
    required this.onToggleHide,
    required this.onSubmit,
  });

  final TextEditingController user;
  final TextEditingController pass;
  final bool hide;
  final bool busy;
  final String? error;
  final VoidCallback onToggleHide;
  final VoidCallback? onSubmit;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Officer / Admin sign in', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: ink)),
            const SizedBox(height: 6),
            const Text('Use your department officer ID or the Super Admin account.', style: TextStyle(color: Color(0xFF64748B))),
            const SizedBox(height: 20),
            TextField(
              controller: user,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: 'Username', hintText: 'officer.d002 or superadmin'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: pass,
              obscureText: hide,
              onSubmitted: (_) => onSubmit?.call(),
              decoration: InputDecoration(
                labelText: 'Password',
                suffixIcon: IconButton(
                  onPressed: onToggleHide,
                  icon: Icon(hide ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                ),
              ),
            ),
            if (error != null) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: const Color(0xFFFEE2E2), borderRadius: BorderRadius.circular(12)),
                child: Text(error!, style: const TextStyle(color: Color(0xFF991B1B), fontWeight: FontWeight.w600)),
              ),
            ],
            const SizedBox(height: 18),
            FilledButton(
              onPressed: onSubmit,
              child: busy
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Text('Sign in'),
            ),
          ],
        ),
      ),
    );
  }
}
