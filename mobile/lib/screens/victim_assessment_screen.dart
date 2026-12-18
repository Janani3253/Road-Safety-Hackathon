import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../core/theme.dart';
import '../models/victim_assessment_input.dart';

class VictimAssessmentScreen extends StatefulWidget {
  const VictimAssessmentScreen({
    required this.incidentId,
    required this.onSubmit,
    this.initialAccidentType,
    super.key,
  });

  final int incidentId;
  final Future<void> Function(VictimAssessmentInput) onSubmit;
  final String? initialAccidentType;

  @override
  State<VictimAssessmentScreen> createState() => _VictimAssessmentScreenState();
}

class _VictimAssessmentScreenState extends State<VictimAssessmentScreen> {
  final _formKey = GlobalKey<FormState>();
  final _totalVictims = TextEditingController();
  final _consciousVictims = TextEditingController(text: '0');
  final _unconsciousVictims = TextEditingController(text: '0');
  final _accidentType = TextEditingController();
  final _visibleInjuries = TextEditingController();
  final _observations = TextEditingController();
  final _requiredFacilities = TextEditingController();
  bool _isSubmitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _accidentType.text = widget.initialAccidentType ?? '';
    _totalVictims.addListener(_refreshUnknownCount);
    _consciousVictims.addListener(_refreshUnknownCount);
    _unconsciousVictims.addListener(_refreshUnknownCount);
  }

  int get _unknownVictims => (_count(_totalVictims) -
          _count(_consciousVictims) -
          _count(_unconsciousVictims))
      .clamp(0, 10000)
      .toInt();

  int _count(TextEditingController controller) =>
      int.tryParse(controller.text.trim()) ?? 0;

  void _refreshUnknownCount() {
    if (mounted) setState(() {});
  }

  String? _validateCount(String? value) {
    final count = int.tryParse(value?.trim() ?? '');
    if (count == null || count < 0 || count > 10000) {
      return 'Enter a whole number from 0 to 10,000.';
    }
    if (_count(_consciousVictims) + _count(_unconsciousVictims) >
        _count(_totalVictims)) {
      return 'Known counts cannot exceed the total.';
    }
    return null;
  }

  List<String> _facilityIds() => _requiredFacilities.text
      .split(',')
      .map((value) => value.trim().toLowerCase())
      .where((value) => value.isNotEmpty)
      .toSet()
      .toList(growable: false);

  String? _validateFacilities(String? value) {
    final ids = _facilityIds();
    if (ids.length > 30) return 'Enter no more than 30 facility identifiers.';
    if (ids.any((id) => !RegExp(r'^[a-z0-9][a-z0-9_-]{0,63}$').hasMatch(id))) {
      return 'Use lowercase letters, numbers, underscores, or hyphens.';
    }
    final nonEmpty = (value ?? '')
        .split(',')
        .map((entry) => entry.trim())
        .where((entry) => entry.isNotEmpty)
        .toList();
    if (nonEmpty.length != ids.length) {
      return 'Remove duplicate facility identifiers.';
    }
    return null;
  }

  Future<void> _submit() async {
    if (_isSubmitting || !_formKey.currentState!.validate()) return;
    setState(() {
      _isSubmitting = true;
      _error = null;
    });
    try {
      await widget.onSubmit(
        VictimAssessmentInput(
          totalVictimCount: _count(_totalVictims),
          consciousVictimCount: _count(_consciousVictims),
          unconsciousVictimCount: _count(_unconsciousVictims),
          accidentType: _accidentType.text,
          visibleInjuries: _visibleInjuries.text,
          observations: _observations.text,
          requiredFacilities: _facilityIds(),
        ),
      );
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() {
        _error = 'Assessment was not confirmed by the server. '
            'Check your connection and try again. $error';
      });
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  void dispose() {
    _totalVictims
      ..removeListener(_refreshUnknownCount)
      ..dispose();
    _consciousVictims
      ..removeListener(_refreshUnknownCount)
      ..dispose();
    _unconsciousVictims
      ..removeListener(_refreshUnknownCount)
      ..dispose();
    _accidentType.dispose();
    _visibleInjuries.dispose();
    _observations.dispose();
    _requiredFacilities.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar:
            AppBar(title: Text('Victim assessment · #${widget.incidentId}')),
        body: SafeArea(
          child: Form(
            key: _formKey,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
              children: [
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: RescueColors.warningBackground,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Text(
                    'Record only what you can observe or report. This is not a '
                    'medical diagnosis or treatment recommendation.',
                    style: TextStyle(
                      color: RescueColors.text,
                      fontSize: 13,
                      height: 1.45,
                    ),
                  ),
                ),
                const SizedBox(height: 18),
                _countField(
                  controller: _totalVictims,
                  label: 'Total number of victims',
                  required: true,
                ),
                const SizedBox(height: 12),
                _countField(
                  controller: _consciousVictims,
                  label: 'Conscious',
                ),
                const SizedBox(height: 12),
                _countField(
                  controller: _unconsciousVictims,
                  label: 'Unconscious',
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(13),
                  decoration: BoxDecoration(
                    color: RescueColors.canvas,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: RescueColors.border),
                  ),
                  child: Text(
                    'Unknown or not yet assessed: $_unknownVictims',
                    style: const TextStyle(
                      color: RescueColors.secondaryText,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _accidentType,
                  maxLength: 80,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    labelText: 'Accident type (if known)',
                    hintText: 'For example, vehicle collision',
                  ),
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _visibleInjuries,
                  minLines: 2,
                  maxLines: 4,
                  maxLength: 10000,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    labelText: 'Visible injuries (observed or reported)',
                  ),
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _observations,
                  minLines: 2,
                  maxLines: 4,
                  maxLength: 10000,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    labelText: 'Additional observations',
                  ),
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _requiredFacilities,
                  maxLength: 2000,
                  textCapitalization: TextCapitalization.none,
                  decoration: const InputDecoration(
                    labelText: 'Required facility IDs (optional)',
                    hintText: 'Comma-separated, for example trauma_center',
                    helperText:
                        'Enter only requirements explicitly reported by a responder.',
                  ),
                  validator: _validateFacilities,
                ),
                if (_error != null) ...[
                  const SizedBox(height: 8),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      _error!,
                      style: const TextStyle(
                        color: RescueColors.red,
                        height: 1.4,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 18),
                SizedBox(
                  height: 56,
                  child: FilledButton.icon(
                    onPressed: _isSubmitting ? null : _submit,
                    icon: _isSubmitting
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.save_outlined),
                    label: Text(
                      _isSubmitting ? 'Saving assessment…' : 'Save assessment',
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );

  Widget _countField({
    required TextEditingController controller,
    required String label,
    bool required = false,
  }) =>
      TextFormField(
        controller: controller,
        keyboardType: TextInputType.number,
        inputFormatters: [FilteringTextInputFormatter.digitsOnly],
        maxLength: 5,
        decoration: InputDecoration(labelText: label),
        validator: required
            ? _validateCount
            : (value) {
                if ((value ?? '').isEmpty) return null;
                return _validateCount(value);
              },
      );
}
