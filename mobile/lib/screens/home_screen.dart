import 'dart:async';

import 'package:flutter/material.dart';

import '../core/config.dart';
import '../core/theme.dart';
import '../models/detection_event.dart';
import '../models/detection_history_record.dart';
import '../services/api_service.dart';
import '../services/detection_engine.dart';
import '../services/detection_history_store.dart';
import '../services/emergency_workflow.dart';
import '../services/incident_outbox_store.dart';
import '../services/location_service.dart';
import '../services/motion_sensor_service.dart';
import '../services/auth_service.dart';
import '../widgets/pulse_mark.dart';
import 'auth_screen.dart';
import 'emergency_alert_screen.dart';
import 'welcome_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({
    this.apiService,
    this.sensorMonitoringService,
    this.locationService,
    this.historyStore,
    this.outboxStore,
    super.key,
  });

  final ApiService? apiService;
  final SensorMonitoringService? sensorMonitoringService;
  final LocationService? locationService;
  final DetectionHistoryStore? historyStore;
  final IncidentOutboxStore? outboxStore;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  late final ApiService _apiService;
  late final SensorMonitoringService _sensorService;
  late final LocationService _locationService;
  late final DetectionHistoryStore _historyStore;
  late final IncidentOutboxStore _outboxStore;
  late final AuthService _authService;
  late final bool _ownsApiService;

  String _apiStatus = 'Checking backend connection';
  String _sensorStatus = 'Monitoring is off';
  String _locationStatus = 'Checking location availability';
  String? _historyError;
  String? _outboxError;
  bool _historySyncing = false;
  bool _historyRequiresSignIn = false;
  Timer? _historySyncTimer;
  List<DetectionHistoryRecord> _history = const [];
  List<PendingIncidentReport> _pendingReports = const [];
  bool _isMonitoring = false;
  bool _isStarting = false;
  bool _resumeMonitoringOnForeground = false;
  bool _alertOpen = false;
  EmergencyWorkflow? _currentWorkflow;
  int _selectedIndex = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _ownsApiService = widget.apiService == null;
    _apiService = widget.apiService ?? ApiService();
    _locationService = widget.locationService ?? LocationService();
    _historyStore =
        widget.historyStore ?? SharedPreferencesDetectionHistoryStore();
    _outboxStore = widget.outboxStore ?? FlutterSecureIncidentOutboxStore();
    _authService = AuthService();
    _sensorService = widget.sensorMonitoringService ??
        SensorMonitoringService(
          source: PluginMotionSensorSource(),
          engine: AccidentDetectionEngine(
            config: DetectionConfig(
              samplingPeriod: Duration(
                milliseconds:
                    AppConfig.sensorSampleIntervalMs.clamp(20, 1000).toInt(),
              ),
              impactThreshold: AppConfig.impactThreshold,
              combinedAccelerationThreshold:
                  AppConfig.combinedAccelerationThreshold,
              rotationThreshold: AppConfig.rotationThreshold,
            ),
          ),
        );
    unawaited(_checkBackend());
    unawaited(_refreshLocationAvailability());
    unawaited(_loadHistory());
    unawaited(_loadPendingReports());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(_currentWorkflow?.checkVerificationExpiry());
      if (_selectedIndex == 1) _startHistoryPolling();
      if (_resumeMonitoringOnForeground) {
        _resumeMonitoringOnForeground = false;
        unawaited(_startMonitoring());
      }
      unawaited(_refreshLocationAvailability());
    } else if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      _historySyncTimer?.cancel();
      _historySyncTimer = null;
      if (_isMonitoring || _sensorService.isRunning) {
        _resumeMonitoringOnForeground = true;
        unawaited(_sensorService.stop());
        if (mounted) {
          setState(() {
            _isMonitoring = false;
            _sensorStatus = 'Paused while the app is in the background';
          });
        }
      }
    }
  }

  Future<void> _checkBackend() async {
    try {
      final result = await _apiService.checkHealth();
      if (!mounted) return;
      setState(() {
        _apiStatus = result.status == 'ok'
            ? 'Backend connected'
            : 'Backend returned an unexpected status';
      });
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() => _apiStatus = 'Backend unavailable (${error.runtimeType})');
    }
  }

  Future<void> _refreshLocationAvailability() async {
    try {
      final availability = await _locationService.checkAvailability();
      if (!mounted) return;
      setState(() {
        _locationStatus = switch (availability) {
          LocationAvailability.available => 'Permission granted',
          LocationAvailability.serviceDisabled => 'GPS is disabled',
          LocationAvailability.permissionRequired => 'Permission needed',
          LocationAvailability.permissionDeniedForever =>
            'Permission blocked in settings',
        };
      });
    } on Exception {
      if (!mounted) return;
      setState(() => _locationStatus = 'GPS availability unknown');
    }
  }

  Future<void> _loadHistory() async {
    try {
      final records = await _historyStore.load();
      if (!mounted) return;
      setState(() {
        _history = records;
        _historyError = null;
      });
      await _refreshHistoryStatuses();
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() =>
          _historyError = 'Could not load local incident history. $error');
    }
  }

  Future<void> _loadPendingReports() async {
    try {
      final reporterScopeId = _apiService.reporterScopeId;
      if (reporterScopeId == null) {
        if (!mounted) return;
        setState(() {
          _pendingReports = const [];
          _outboxError = 'Sign in with the account that created a saved report '
              'to synchronize it.';
        });
        return;
      }
      final reports = await _outboxStore.loadAll(
        reporterScopeId: reporterScopeId,
      );
      if (!mounted) return;
      setState(() {
        _pendingReports = reports;
        _outboxError = null;
      });
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() => _outboxError = 'Could not read saved reports. $error');
    }
  }

  Future<void> _refreshHistoryStatuses() async {
    if (_historySyncing || _history.isEmpty) return;
    setState(() {
      _historySyncing = true;
      _historyRequiresSignIn = false;
    });
    var failed = false;
    var requiresSignIn = false;
    try {
      for (final record in _history) {
        final id = record.incidentId;
        if (id == null) continue;
        try {
          final snapshot = await _apiService.getIncidentStatus(id);
          final updated = record.copyWith(
            backendStatus: snapshot.status,
            verificationStatus: snapshot.verificationStatus,
            lastSyncedAt: DateTime.now(),
          );
          await _historyStore.save(updated);
        } on ApiException catch (error) {
          failed = true;
          if (error.statusCode == 401) {
            requiresSignIn = true;
          }
        } on Exception {
          failed = true;
        }
      }
      final records = await _historyStore.load();
      if (!mounted) return;
      setState(() {
        _history = records;
        _historySyncing = false;
        _historyRequiresSignIn = requiresSignIn;
        _historyError = failed
            ? 'Some server statuses could not be refreshed. '
                'Saved history remains available; try again when online.'
            : null;
      });
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() {
        _historySyncing = false;
        _historyError = 'Could not refresh incident history. $error';
      });
    }
  }

  void _selectTab(int index) {
    setState(() => _selectedIndex = index);
    if (index == 1) {
      unawaited(_loadHistory());
      _startHistoryPolling();
    } else {
      _historySyncTimer?.cancel();
      _historySyncTimer = null;
    }
  }

  void _startHistoryPolling() {
    if (_selectedIndex != 1 || _historySyncTimer != null) return;
    unawaited(_refreshHistoryStatuses());
    _historySyncTimer = Timer.periodic(
      const Duration(seconds: 15),
      (_) => unawaited(_refreshHistoryStatuses()),
    );
  }

  Future<void> _startMonitoring() async {
    if (_isStarting || _isMonitoring || _alertOpen) return;
    setState(() {
      _isStarting = true;
      _sensorStatus = 'Starting motion sensors';
    });
    try {
      await _sensorService.start(
        onDetection: _onDetection,
        onError: _onSensorError,
      );
      if (!mounted) return;
      if (_alertOpen || !_sensorService.isRunning) {
        setState(() {
          _isMonitoring = false;
          _sensorStatus = _alertOpen
              ? 'Paused for emergency verification'
              : 'Sensor stream stopped';
        });
      } else {
        setState(() {
          _isMonitoring = true;
          _sensorStatus = 'Monitoring on this device';
        });
      }
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() {
        _isMonitoring = false;
        _sensorStatus = 'Sensors unavailable (${error.runtimeType})';
      });
    } finally {
      if (mounted) setState(() => _isStarting = false);
    }
  }

  Future<void> _stopMonitoring() async {
    _resumeMonitoringOnForeground = false;
    await _sensorService.stop();
    if (!mounted) return;
    setState(() {
      _isMonitoring = false;
      _sensorStatus = 'Monitoring is off';
    });
  }

  void _onSensorError(Object error) {
    if (!mounted) return;
    setState(() {
      _isMonitoring = false;
      _sensorStatus = 'Sensor stream unavailable (${error.runtimeType})';
    });
  }

  void _onDetection(DetectionEvent event) {
    if (!mounted || _alertOpen) return;
    final workflow = EmergencyWorkflow(
      event: event,
      api: _apiService,
      locationService: _locationService,
      historyStore: _historyStore,
      outboxStore: _outboxStore,
    );
    _launchWorkflow(workflow);
  }

  void _resumePendingReport(PendingIncidentReport report) {
    if (report.reporterScopeId != _apiService.reporterScopeId) {
      setState(
        () => _outboxError =
            'This report belongs to a different account. Sign in with its '
                'original account to synchronize it.',
      );
      return;
    }
    final workflow = EmergencyWorkflow(
      event: report.event,
      api: _apiService,
      locationService: _locationService,
      historyStore: _historyStore,
      outboxStore: _outboxStore,
    );
    _launchWorkflow(workflow);
  }

  void _launchWorkflow(EmergencyWorkflow workflow) {
    if (_alertOpen) {
      workflow.dispose();
      return;
    }
    _alertOpen = true;
    _historySyncTimer?.cancel();
    _historySyncTimer = null;
    _resumeMonitoringOnForeground = false;
    unawaited(_sensorService.stop());
    setState(() {
      _isMonitoring = false;
      _sensorStatus = 'Paused for emergency verification';
    });
    _currentWorkflow = workflow;
    workflow.start();
    unawaited(
      Navigator.of(context)
          .push<void>(
        MaterialPageRoute<void>(
          builder: (_) => EmergencyAlertScreen(workflow: workflow),
        ),
      )
          .then((_) {
        _alertOpen = false;
        if (identical(_currentWorkflow, workflow)) _currentWorkflow = null;
        workflow.dispose();
        unawaited(_loadHistory());
        unawaited(_loadPendingReports());
        if (_selectedIndex == 1) _startHistoryPolling();
      }),
    );
  }

  void _signInAgain() {
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute<void>(builder: (_) => const AuthScreen()),
      (_) => false,
    );
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _historySyncTimer?.cancel();
    unawaited(_sensorService.dispose());
    _currentWorkflow?.dispose();
    if (_ownsApiService) _apiService.close();
    _authService.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 20,
        title: const Row(
          children: [
            PulseMark(size: 32),
            SizedBox(width: 10),
            Text(
              'RescuePulse',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Refresh backend status',
            onPressed: _checkBackend,
            icon: const Icon(Icons.refresh_rounded),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: SafeArea(
        child: _selectedIndex == 0
            ? _buildHome()
            : _selectedIndex == 1
                ? _buildHistory()
                : _buildProfile(),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _selectedIndex,
        onDestinationSelected: _selectTab,
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.grid_view_rounded),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.notifications_none_rounded),
            label: 'Activity',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline_rounded),
            label: 'Profile',
          ),
        ],
      ),
    );
  }

  Widget _buildHome() => ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
        children: [
          Text(
            'RESPONSE CENTER',
            style: const TextStyle(
              color: RescueColors.safeText,
              fontSize: 9,
              fontWeight: FontWeight.w700,
              letterSpacing: 1.4,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            'Stay aware. Stay in control.',
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                  color: RescueColors.text,
                  fontWeight: FontWeight.w700,
                ),
          ),
          const SizedBox(height: 7),
          const Text(
            'Optional on-device motion monitoring. Location is requested only '
            'after a possible event.',
            style: TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 12,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 19),
          if (_pendingReports.isNotEmpty)
            _PendingReportsCard(
              reports: _pendingReports,
              onResume: _resumePendingReport,
            ),
          if (_outboxError != null)
            _InlineNotice(message: _outboxError!, color: RescueColors.red),
          _StatusCard(
            title: 'Backend connection',
            detail: _apiStatus,
            icon: Icons.hub_outlined,
            color: _apiStatus == 'Backend connected'
                ? RescueColors.green
                : RescueColors.amber,
          ),
          const SizedBox(height: 9),
          _StatusCard(
            title: 'Motion sensors',
            detail: _sensorStatus,
            icon: Icons.sensors_rounded,
            color: _isMonitoring ? RescueColors.green : RescueColors.amber,
          ),
          const SizedBox(height: 9),
          _StatusCard(
            title: 'GPS',
            detail: _locationStatus,
            icon: Icons.location_on_outlined,
            color: _locationStatus == 'Permission granted'
                ? RescueColors.green
                : RescueColors.amber,
          ),
          const SizedBox(height: 21),
          Container(
            padding: const EdgeInsets.all(17),
            decoration: BoxDecoration(
              color: RescueColors.white,
              border: Border.all(color: RescueColors.border),
              borderRadius: BorderRadius.circular(18),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Accident detection prototype',
                  style: TextStyle(
                    color: RescueColors.text,
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'A configurable rule-based baseline monitors accelerometer '
                  'and gyroscope patterns while this app is active. It is not '
                  'a validated detector and can miss or falsely flag events.',
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 11,
                    height: 1.55,
                  ),
                ),
                const SizedBox(height: 14),
                SizedBox(
                  width: double.infinity,
                  height: 52,
                  child: FilledButton.icon(
                    onPressed: _isStarting
                        ? null
                        : _isMonitoring
                            ? _stopMonitoring
                            : _startMonitoring,
                    icon: Icon(
                      _isMonitoring
                          ? Icons.stop_circle_outlined
                          : Icons.play_circle_outline_rounded,
                    ),
                    label: Text(
                      _isStarting
                          ? 'Starting…'
                          : _isMonitoring
                              ? 'Stop monitoring'
                              : 'Start motion monitoring',
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                const Text(
                  'Monitoring pauses when the app is backgrounded and resumes '
                  'only if you had enabled it.',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 10,
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 21),
          Row(
            children: [
              const Expanded(
                child: Text(
                  'Recent detections',
                  style: TextStyle(
                    color: RescueColors.text,
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              TextButton(
                onPressed: () => setState(() => _selectedIndex = 1),
                child: const Text('View all'),
              ),
            ],
          ),
          if (_history.isEmpty)
            const Text(
              'No detection events stored on this device.',
              style: TextStyle(color: RescueColors.secondaryText, fontSize: 11),
            )
          else
            ..._history.take(3).map(_HistoryTile.new),
        ],
      );

  Widget _buildProfile() => ListView(
        padding: const EdgeInsets.fromLTRB(20, 22, 20, 30),
        children: [
          Text(
            'Profile & settings',
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                  color: RescueColors.text,
                  fontWeight: FontWeight.w800,
                ),
          ),
          const SizedBox(height: 6),
          const Text(
            'Manage this secure mobile response session.',
            style: TextStyle(color: RescueColors.secondaryText),
          ),
          const SizedBox(height: 20),
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: RescueColors.white,
              border: Border.all(color: RescueColors.border),
              borderRadius: BorderRadius.circular(18),
            ),
            child: const Row(
              children: [
                CircleAvatar(
                  radius: 24,
                  backgroundColor: RescueColors.safeBackground,
                  child: Icon(
                    Icons.verified_user_outlined,
                    color: RescueColors.safeText,
                  ),
                ),
                SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Authenticated response session',
                        style: TextStyle(
                          color: RescueColors.text,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      SizedBox(height: 5),
                      Text(
                        'Your access token is stored using secure platform storage.',
                        style: TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: RescueColors.white,
              border: Border.all(color: RescueColors.border),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Session settings',
                  style: TextStyle(
                    color: RescueColors.text,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Logging out removes the saved token from this device. You can sign in again at any time.',
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 12,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: RescueColors.red,
                      side: const BorderSide(color: Color(0xFFFECACA)),
                    ),
                    onPressed: () async {
                      await _authService.logout();
                      if (!mounted) return;
                      Navigator.of(context).pushAndRemoveUntil(
                        MaterialPageRoute<void>(
                          builder: (_) => const WelcomeScreen(),
                        ),
                        (_) => false,
                      );
                    },
                    icon: const Icon(Icons.logout_rounded),
                    label: const Text('Log out'),
                  ),
                ),
              ],
            ),
          ),
        ],
      );

  Widget _buildHistory() => ListView(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 28),
        children: [
          Text(
            'Recent detections',
            style: Theme.of(context)
                .textTheme
                .headlineSmall
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 6),
          const Text(
            'Stored on this device. Raw sensor samples and GPS coordinates are '
            'not saved in this history.',
            style: TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 11,
              height: 1.45,
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Text(
                  _historySyncing
                      ? 'Refreshing server incident statuses…'
                      : 'Server status is shown for submitted reports.',
                  style: const TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 11,
                  ),
                ),
              ),
              IconButton(
                tooltip: 'Refresh history and server statuses',
                onPressed: _historySyncing
                    ? null
                    : () async {
                        await _loadHistory();
                        await _loadPendingReports();
                      },
                icon: _historySyncing
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.refresh_rounded),
              ),
            ],
          ),
          if (_historyError != null)
            _InlineNotice(message: _historyError!, color: RescueColors.amber),
          if (_historyRequiresSignIn)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: _signInAgain,
                icon: const Icon(Icons.login_rounded),
                label: const Text('Sign in again to synchronize'),
              ),
            ),
          if (_outboxError != null)
            _InlineNotice(message: _outboxError!, color: RescueColors.red),
          if (_pendingReports.isNotEmpty) ...[
            const SizedBox(height: 12),
            const Text(
              'Reports waiting to synchronize',
              style: TextStyle(
                color: RescueColors.text,
                fontSize: 13,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 8),
            _PendingReportsCard(
              reports: _pendingReports,
              onResume: _resumePendingReport,
            ),
          ],
          const SizedBox(height: 15),
          if (_history.isEmpty)
            const Text(
              'No detection events yet.',
              style: TextStyle(
                color: RescueColors.secondaryText,
                fontSize: 12,
              ),
            )
          else
            ..._history.map(_HistoryTile.new),
        ],
      );
}

class _StatusCard extends StatelessWidget {
  const _StatusCard({
    required this.title,
    required this.detail,
    required this.icon,
    required this.color,
  });

  final String title;
  final String detail;
  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: RescueColors.white,
          border: Border.all(color: RescueColors.border),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          children: [
            Icon(icon, color: color, size: 18),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: RescueColors.text,
                      fontSize: 11,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    detail,
                    style: TextStyle(
                      color: color == RescueColors.amber
                          ? const Color(0xFF92400E)
                          : color,
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
}

class _HistoryTile extends StatelessWidget {
  const _HistoryTile(this.record);

  final DetectionHistoryRecord record;

  @override
  Widget build(BuildContext context) {
    final (
      label,
      color
    ) = record.verificationStatus != null || record.backendStatus != null
        ? _serverStatusPresentation(record)
        : switch (record.status) {
            DetectionRecordStatus.detected => ('Detected', RescueColors.amber),
            DetectionRecordStatus.pending => (
                'Pending verification',
                RescueColors.amber
              ),
            DetectionRecordStatus.cancelled => (
                'Cancelled',
                RescueColors.safeText
              ),
            DetectionRecordStatus.confirmed => (
                'Help request confirmed',
                RescueColors.red
              ),
            DetectionRecordStatus.unanswered => (
                'No response · pending only',
                RescueColors.amber
              ),
            DetectionRecordStatus.expired => (
                'Verification expired',
                RescueColors.amber
              ),
            DetectionRecordStatus.submissionFailed => (
                'Submission failed',
                RescueColors.red
              ),
          };
    return Container(
      margin: const EdgeInsets.only(bottom: 9),
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: RescueColors.white,
        border: Border.all(color: RescueColors.border),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.sensors_rounded, color: color, size: 18),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: TextStyle(color: color, fontSize: 11)),
                const SizedBox(height: 4),
                Text(
                  record.detectedAt.toLocal().toString(),
                  style: const TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 10,
                  ),
                ),
                if (record.incidentId != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    'Server incident #${record.incidentId}'
                    '${record.backendStatus == null ? '' : ' · ${_humanizeStatus(record.backendStatus!)}'}',
                    style: const TextStyle(
                      color: RescueColors.secondaryText,
                      fontSize: 10,
                    ),
                  ),
                  if (record.lastSyncedAt != null)
                    Text(
                      'Last synchronized ${record.lastSyncedAt!.toLocal()}',
                      style: const TextStyle(
                        color: RescueColors.secondaryText,
                        fontSize: 9,
                      ),
                    ),
                ],
                const SizedBox(height: 6),
                Text(
                  record.summary,
                  style: const TextStyle(
                    color: RescueColors.text,
                    fontSize: 10,
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  (String, Color) _serverStatusPresentation(DetectionHistoryRecord record) {
    if (record.verificationStatus == 'cancelled' ||
        record.backendStatus == 'cancelled') {
      return ('Cancelled by user', RescueColors.safeText);
    }
    if (record.verificationStatus == 'expired') {
      return ('Expired without confirmation', RescueColors.amber);
    }
    if (record.verificationStatus == 'pending') {
      return (
        record.status == DetectionRecordStatus.unanswered
            ? 'No response · server report still pending'
            : 'Pending server verification',
        RescueColors.amber,
      );
    }
    return switch (record.backendStatus) {
      'verified' => ('Help request confirmed', RescueColors.red),
      'assessment_completed' => ('Assessment recorded', RescueColors.red),
      'ambulance_assigned' => ('Ambulance assigned', RescueColors.red),
      'hospital_assigned' => ('Hospital selected', RescueColors.red),
      'rescue_in_progress' => ('Rescue in progress', RescueColors.red),
      'completed' => ('Completed', RescueColors.safeText),
      _ => ('Server status unavailable', RescueColors.secondaryText),
    };
  }

  String _humanizeStatus(String status) => switch (status) {
        'verification_pending' => 'pending verification',
        'verified' => 'confirmed',
        'assessment_completed' => 'assessment recorded',
        'ambulance_assigned' => 'ambulance assigned',
        'hospital_assigned' => 'hospital selected',
        'rescue_in_progress' => 'rescue in progress',
        'completed' => 'completed',
        'cancelled' => 'cancelled',
        _ => status.replaceAll('_', ' '),
      };
}

class _PendingReportsCard extends StatelessWidget {
  const _PendingReportsCard({
    required this.reports,
    required this.onResume,
  });

  final List<PendingIncidentReport> reports;
  final ValueChanged<PendingIncidentReport> onResume;

  @override
  Widget build(BuildContext context) => Column(
        children: reports
            .map(
              (report) => Container(
                margin: const EdgeInsets.only(bottom: 9),
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: RescueColors.warningBackground,
                  border: Border.all(color: const Color(0xFFFCD34D)),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(
                          Icons.cloud_upload_outlined,
                          color: RescueColors.amber,
                          size: 19,
                        ),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            'Report saved on this device',
                            style: TextStyle(
                              color: RescueColors.text,
                              fontWeight: FontWeight.w700,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Text(
                      report.cancelRequested
                          ? 'Cancellation is waiting for server confirmation.'
                          : 'Retrying uses the same request ID to prevent duplicates.',
                      style: const TextStyle(
                        color: RescueColors.secondaryText,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                    Align(
                      alignment: Alignment.centerRight,
                      child: TextButton.icon(
                        onPressed: () => onResume(report),
                        icon: const Icon(Icons.sync_rounded),
                        label: Text(
                          report.cancelRequested
                              ? 'Sync cancellation'
                              : 'Resume synchronization',
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            )
            .toList(growable: false),
      );
}

class _InlineNotice extends StatelessWidget {
  const _InlineNotice({required this.message, required this.color});

  final String message;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(bottom: 9),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: color == RescueColors.red
              ? RescueColors.dangerBackground
              : RescueColors.warningBackground,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Text(
          message,
          style: TextStyle(color: color, fontSize: 11, height: 1.4),
        ),
      );
}
