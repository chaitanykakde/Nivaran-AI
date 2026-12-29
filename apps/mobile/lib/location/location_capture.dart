/// Cross-platform GPS capture with clear error codes and web-safe behavior.
library;

import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

enum LocationCaptureError {
  serviceDisabled,
  permissionDenied,
  permissionDeniedForever,
  timeout,
  insecureContext,
  unknown,
}

class LocationCaptureException implements Exception {
  const LocationCaptureException(this.code, [this.message]);

  final LocationCaptureError code;
  final String? message;

  @override
  String toString() => 'LocationCaptureException($code): ${message ?? ''}';
}

class LocationCaptureResult {
  const LocationCaptureResult({
    required this.latitude,
    required this.longitude,
    this.accuracyMeters,
  });

  final double latitude;
  final double longitude;
  final double? accuracyMeters;
}

abstract class LocationCapture {
  Future<LocationCaptureResult> capture({bool highAccuracy = false});
  Future<void> openSettings() async {}
  Future<void> openLocationSettings() async {}
}

class GeolocatorLocationCapture implements LocationCapture {
  const GeolocatorLocationCapture({
    this.timeout = const Duration(seconds: 15),
  });

  final Duration timeout;

  @override
  Future<void> openSettings() => Geolocator.openAppSettings();

  @override
  Future<void> openLocationSettings() => Geolocator.openLocationSettings();

  @override
  Future<LocationCaptureResult> capture({bool highAccuracy = false}) async {
    // Match the website: ask for a normal fix first. High accuracy is only
    // for a retry after a GPS pin is already on the draft.
    final settings = LocationSettings(
      accuracy: highAccuracy ? LocationAccuracy.high : LocationAccuracy.medium,
      timeLimit: timeout,
    );

    try {
      if (kIsWeb) {
        // On web, calling checkPermission() + requestPermission() + getCurrentPosition()
        // double-triggers browser geolocation and stalls in Safari/Chrome WebViews.
        // Calling getCurrentPosition directly prompts once cleanly.
        final pos = await Geolocator.getCurrentPosition(locationSettings: settings)
            .timeout(timeout);
        return _result(pos);
      }

      // Ask immediately. A later GPS wait should not delay the system prompt.
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.unableToDetermine) {
        permission = await Geolocator.requestPermission();
      }

      final enabled = await Geolocator.isLocationServiceEnabled();
      if (!enabled) {
        await Geolocator.openLocationSettings();
        throw const LocationCaptureException(LocationCaptureError.serviceDisabled);
      }

      if (permission == LocationPermission.denied) {
        throw const LocationCaptureException(LocationCaptureError.permissionDenied);
      }
      if (permission == LocationPermission.deniedForever) {
        throw const LocationCaptureException(
            LocationCaptureError.permissionDeniedForever);
      }

      try {
        final pos =
            await Geolocator.getCurrentPosition(locationSettings: settings)
                .timeout(timeout);
        return _result(pos);
      } catch (error) {
        if (!_isMissingFix(error)) rethrow;
        final last = await Geolocator.getLastKnownPosition();
        if (last != null && _isRecent(last)) return _result(last);
        throw const LocationCaptureException(LocationCaptureError.timeout);
      }
    } on LocationCaptureException {
      rethrow;
    } on PermissionDeniedException catch (e) {
      throw LocationCaptureException(
          LocationCaptureError.permissionDenied, e.message);
    } on LocationServiceDisabledException catch (e) {
      throw LocationCaptureException(
          LocationCaptureError.serviceDisabled, e.toString());
    } on TimeoutException catch (e) {
      throw LocationCaptureException(LocationCaptureError.timeout, e.message);
    } catch (e) {
      final msg = e.toString().toLowerCase();
      if (msg.contains('secure') ||
          msg.contains('https') ||
          msg.contains('origin')) {
        throw LocationCaptureException(
            LocationCaptureError.insecureContext, e.toString());
      }
      if (msg.contains('denied') || msg.contains('permission')) {
        throw LocationCaptureException(
            LocationCaptureError.permissionDenied, e.toString());
      }
      if (msg.contains('timeout') ||
          msg.contains('expired') ||
          msg.contains('locationunknown') ||
          msg.contains('location unknown') ||
          msg.contains('kclerrordomain')) {
        throw LocationCaptureException(LocationCaptureError.timeout, e.toString());
      }
      throw LocationCaptureException(LocationCaptureError.unknown, e.toString());
    }
  }

  bool _isMissingFix(Object error) {
    if (error is TimeoutException) return true;
    final msg = error.toString().toLowerCase();
    return msg.contains('timeout') ||
        msg.contains('expired') ||
        msg.contains('locationunknown') ||
        msg.contains('location unknown') ||
        msg.contains('kclerrordomain');
  }

  bool _isRecent(Position position) {
    final age = DateTime.now().difference(position.timestamp);
    return !age.isNegative && age <= const Duration(seconds: 45);
  }

  LocationCaptureResult _result(Position pos) => LocationCaptureResult(
        latitude: pos.latitude,
        longitude: pos.longitude,
        accuracyMeters: pos.accuracy,
      );
}
