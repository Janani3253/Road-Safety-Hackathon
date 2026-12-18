class VictimAssessmentInput {
  const VictimAssessmentInput({
    required this.totalVictimCount,
    required this.consciousVictimCount,
    required this.unconsciousVictimCount,
    this.accidentType,
    this.visibleInjuries,
    this.observations,
    this.requiredFacilities = const [],
  });

  final int totalVictimCount;
  final int consciousVictimCount;
  final int unconsciousVictimCount;
  final String? accidentType;
  final String? visibleInjuries;
  final String? observations;
  final List<String> requiredFacilities;

  int get unknownVictimCount =>
      totalVictimCount - consciousVictimCount - unconsciousVictimCount;

  Map<String, Object?> toJson() => {
        'total_victim_count': totalVictimCount,
        'conscious_victim_count': consciousVictimCount,
        'unconscious_victim_count': unconsciousVictimCount,
        'accident_type': _optionalText(accidentType),
        'visible_injuries': _optionalText(visibleInjuries),
        'observations': _optionalText(observations),
        'required_facilities':
            requiredFacilities.isEmpty ? null : requiredFacilities,
      };

  static String? _optionalText(String? value) {
    final trimmed = value?.trim();
    return trimmed == null || trimmed.isEmpty ? null : trimmed;
  }
}
