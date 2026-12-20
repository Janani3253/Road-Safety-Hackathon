import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../models/detection_history_record.dart';

abstract interface class DetectionHistoryStore {
  Future<List<DetectionHistoryRecord>> load();
  Future<void> save(DetectionHistoryRecord record);
}

class SharedPreferencesDetectionHistoryStore implements DetectionHistoryStore {
  SharedPreferencesDetectionHistoryStore({
    Future<SharedPreferences> Function()? preferencesLoader,
    this.maxRecords = 20,
  }) : _preferencesLoader = preferencesLoader ?? SharedPreferences.getInstance;

  final Future<SharedPreferences> Function() _preferencesLoader;
  final int maxRecords;
  static const _storageKey = 'rescuepulse_detection_history';

  @override
  Future<List<DetectionHistoryRecord>> load() async {
    final preferences = await _preferencesLoader();
    final values = preferences.getStringList(_storageKey) ?? const [];
    return values
        .map(
          (value) => DetectionHistoryRecord.fromJson(
            jsonDecode(value) as Map<String, dynamic>,
          ),
        )
        .toList(growable: false);
  }

  @override
  Future<void> save(DetectionHistoryRecord record) async {
    final preferences = await _preferencesLoader();
    final records = await load();
    final updated = [
      record,
      ...records.where((entry) => entry.id != record.id),
    ].take(maxRecords);
    await preferences.setStringList(
      _storageKey,
      updated.map((entry) => entry.encode()).toList(growable: false),
    );
  }
}
