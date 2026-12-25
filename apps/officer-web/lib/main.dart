import 'package:flutter/material.dart';

import 'login_page.dart';
import 'theme.dart';

void main() => runApp(const OfficerApp());

class OfficerApp extends StatelessWidget {
  const OfficerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Nivaran Officer / Admin',
      debugShowCheckedModeBanner: false,
      theme: officerTheme(),
      home: const LoginPage(),
    );
  }
}
