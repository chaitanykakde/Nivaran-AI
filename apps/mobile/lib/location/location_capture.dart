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
  Future<LocationCaptureResult> capture();
  Future<void> openSettings() async {}
}

class GeolocatorLocationCapture implements LocationCapture {
  const GeolocatorLocationCapture({
    this.timeout = const Duration(seconds: 12),
  });

  final Duration timeout;

  @override
  Future<void> openSettings() => Geolocator.openAppSettings();

  @override
  Future<LocationCaptureResult> capture() async {
    final settings = LocationSettings(
      accuracy: LocationAccuracy.medium,
      timeLimit: timeout,
    );

    try {
      if (kIsWeb) {
        // On web, calling checkPermission() + requestPermission() + getCurrentPosition()
        // double-triggers browser geolocation and stalls in Safari/Chrome WebViews.
        // Calling getCurrentPosition directly prompts once cleanly.
        final pos = await Geolocator.getCurrentPosition(locationSettings: settings);
        return LocationCaptureResult(
          latitude: pos.latitude,
          longitude: pos.longitude,
          accuracyMeters: pos.accuracy,
        );
      }

      final enabled = await Geolocator.isLocationServiceEnabled();
      if (!enabled) {
        throw const LocationCaptureException(LocationCaptureError.serviceDisabled);
      }

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied) {
        throw const LocationCaptureException(LocationCaptureError.permissionDenied);
      }
      if (permission == LocationPermission.deniedForever) {
        throw const LocationCaptureException(LocationCaptureError.permissionDeniedForever);
      }

      try {
        final pos = await Geolocator.getCurrentPosition(locationSettings: settings);
        return LocationCaptureResult(
          latitude: pos.latitude,
          longitude: pos.longitude,
          accuracyMeters: pos.accuracy,
        );
      } on TimeoutException {
        final last = await Geolocator.getLastKnownPosition();
        if (last != null) {
          return LocationCaptureResult(
            latitude: last.latitude,
            longitude: last.longitude,
            accuracyMeters: last.accuracy,
          );
        }
        throw const LocationCaptureException(LocationCaptureError.timeout);
      }
    } on LocationCaptureException {
      rethrow;
    } on PermissionDeniedException catch (e) {
      throw LocationCaptureException(LocationCaptureError.permissionDenied, e.message);
    } on LocationServiceDisabledException catch (e) {
      throw LocationCaptureException(LocationCaptureError.serviceDisabled, e.toString());
    } on TimeoutException catch (e) {
      throw LocationCaptureException(LocationCaptureError.timeout, e.message);
    } catch (e) {
      final msg = e.toString().toLowerCase();
      if (msg.contains('secure') || msg.contains('https') || msg.contains('origin')) {
        throw LocationCaptureException(LocationCaptureError.insecureContext, e.toString());
      }
      if (msg.contains('denied') || msg.contains('permission')) {
        throw LocationCaptureException(LocationCaptureError.permissionDenied, e.toString());
      }
      if (msg.contains('timeout') || msg.contains('expired')) {
        throw LocationCaptureException(LocationCaptureError.timeout, e.toString());
      }
      throw LocationCaptureException(LocationCaptureError.unknown, e.toString());
    }
  }
}
