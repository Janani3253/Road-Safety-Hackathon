import 'dart:async';

import 'package:geolocator/geolocator.dart';

import '../models/detection_event.dart';

enum DeviceLocationPermission { granted, denied, deniedForever }

enum LocationAvailability {
  available,
  serviceDisabled,
  permissionRequired,
  permissionDeniedForever,
}

abstract interface class LocationPlatform {
  Future<bool> isServiceEnabled();
  Future<DeviceLocationPermission> checkPermission();
  Future<DeviceLocationPermission> requestPermission();
  Future<bool> hasBackgroundPermission();
  Future<bool> openAppSettings();
  Future<LocationFix> getCurrentFix();
}

class GeolocatorLocationPlatform implements LocationPlatform {
  @override
  Future<bool> isServiceEnabled() => Geolocator.isLocationServiceEnabled();

  @override
  Future<DeviceLocationPermission> checkPermission() async =>
      _mapPermission(await Geolocator.checkPermission());

  @override
  Future<DeviceLocationPermission> requestPermission() async =>
      _mapPermission(await Geolocator.requestPermission());

  @override
  Future<bool> hasBackgroundPermission() async =>
      await Geolocator.checkPermission() == LocationPermission.always;

  @override
  Future<bool> openAppSettings() => Geolocator.openAppSettings();

  @override
  Future<LocationFix> getCurrentFix() async {
    final position = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: Duration(seconds: 12),
      ),
    );
    return LocationFix(
      latitude: position.latitude,
      longitude: position.longitude,
      accuracyMeters: position.accuracy,
    );
  }

  DeviceLocationPermission _mapPermission(LocationPermission permission) =>
      switch (permission) {
        LocationPermission.whileInUse ||
        LocationPermission.always =>
          DeviceLocationPermission.granted,
        LocationPermission.deniedForever =>
          DeviceLocationPermission.deniedForever,
        _ => DeviceLocationPermission.denied,
      };
}

class LocationUnavailableException implements Exception {
  const LocationUnavailableException(this.message);

  final String message;

  @override
  String toString() => message;
}

class LocationService {
  LocationService({LocationPlatform? platform})
      : _platform = platform ?? GeolocatorLocationPlatform();

  final LocationPlatform _platform;

  Future<LocationAvailability> checkAvailability() async {
    if (!await _platform.isServiceEnabled()) {
      return LocationAvailability.serviceDisabled;
    }
    return switch (await _platform.checkPermission()) {
      DeviceLocationPermission.granted => LocationAvailability.available,
      DeviceLocationPermission.denied =>
        LocationAvailability.permissionRequired,
      DeviceLocationPermission.deniedForever =>
        LocationAvailability.permissionDeniedForever,
    };
  }

  Future<bool> hasBackgroundPermission() =>
      _platform.hasBackgroundPermission();

  Future<DeviceLocationPermission> requestForegroundPermission() =>
      _platform.requestPermission();

  Future<bool> openAppSettings() => _platform.openAppSettings();

  Future<LocationFix> requestCurrentFix() async {
    if (!await _platform.isServiceEnabled()) {
      throw const LocationUnavailableException(
        'Location services are disabled on this device.',
      );
    }
    var permission = await _platform.checkPermission();
    if (permission == DeviceLocationPermission.denied) {
      permission = await _platform.requestPermission();
    }
    if (permission != DeviceLocationPermission.granted) {
      throw LocationUnavailableException(
        permission == DeviceLocationPermission.deniedForever
            ? 'Location permission is disabled for this app in device settings.'
            : 'Location permission was denied.',
      );
    }
    try {
      return await _platform.getCurrentFix();
    } on TimeoutException {
      throw const LocationUnavailableException(
        'A GPS fix was not available before the location request timed out.',
      );
    } on LocationServiceDisabledException {
      throw const LocationUnavailableException(
        'Location services were disabled while requesting a GPS fix.',
      );
    }
  }
}
