import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/services/location_service.dart';

import 'test_fakes.dart';

void main() {
  group('LocationService', () {
    test('does not request a location when GPS is disabled', () async {
      final platform = FakeLocationPlatform()..enabled = false;
      final service = LocationService(platform: platform);

      expect(
        await service.checkAvailability(),
        LocationAvailability.serviceDisabled,
      );
      await expectLater(
        service.requestCurrentFix(),
        throwsA(isA<LocationUnavailableException>()),
      );
      expect(platform.locationRequests, 0);
    });

    test('denied permission blocks location collection', () async {
      final platform = FakeLocationPlatform()
        ..permission = DeviceLocationPermission.denied
        ..requestedPermission = DeviceLocationPermission.denied;
      final service = LocationService(platform: platform);

      await expectLater(
        service.requestCurrentFix(),
        throwsA(isA<LocationUnavailableException>()),
      );
      expect(platform.locationRequests, 0);
    });

    test('location is acquired after permission is granted', () async {
      final platform = FakeLocationPlatform()
        ..permission = DeviceLocationPermission.denied;
      final service = LocationService(platform: platform);

      final fix = await service.requestCurrentFix();

      expect(fix.latitude, 12.9716);
      expect(platform.locationRequests, 1);
    });
  });
}
