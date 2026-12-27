import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../api/models.dart';

abstract class ReceiptStore {
  Future<List<SavedReceipt>> load();
  Future<void> upsert(SavedReceipt receipt);
}

class MemoryReceiptStore implements ReceiptStore {
  final List<SavedReceipt> _items = [];

  @override
  Future<List<SavedReceipt>> load() async => List<SavedReceipt>.from(_items);

  @override
  Future<void> upsert(SavedReceipt receipt) async {
    _items.removeWhere((e) => e.grievanceId == receipt.grievanceId);
    _items.insert(0, receipt);
  }
}

class PrefsReceiptStore implements ReceiptStore {
  // Data epoch changes only for an explicit operational reset, not each release.
  static const _epoch = String.fromEnvironment('NIVARAN_DATA_EPOCH',
      defaultValue: 'fresh-2026-12-26');
  static const _key = 'nivaran.receipts.$_epoch';

  @override
  Future<List<SavedReceipt>> load() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('nivaran.receipts.v1');
    final raw = prefs.getString(_key);
    if (raw == null || raw.isEmpty) return [];
    try {
      final decoded = jsonDecode(raw);
      if (decoded is! List) return [];
      return decoded
          .whereType<Map>()
          .map((e) => SavedReceipt.fromJson(Map<String, dynamic>.from(e)))
          .toList();
    } catch (_) {
      return [];
    }
  }

  @override
  Future<void> upsert(SavedReceipt receipt) async {
    final items = await load();
    items.removeWhere((e) => e.grievanceId == receipt.grievanceId);
    items.insert(0, receipt);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      _key,
      jsonEncode(items.take(20).map((e) => e.toJson()).toList()),
    );
  }
}
