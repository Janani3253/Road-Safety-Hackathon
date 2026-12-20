package com.example.rescuelpulse_ai

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val channelName = "rescuelpulse/background_monitoring"
    private val notificationPermissionRequest = 7134
    private var pendingStartResult: MethodChannel.Result? = null
    private var pendingStartArguments: Map<*, *>? = null
    private val foregroundHandler = Handler(Looper.getMainLooper())
    private val foregroundHeartbeat = object : Runnable {
        override fun run() {
            setAppForeground(true)
            foregroundHandler.postDelayed(this, FOREGROUND_HEARTBEAT_MS)
        }
    }

    override fun onResume() {
        super.onResume()
        foregroundHandler.removeCallbacks(foregroundHeartbeat)
        foregroundHeartbeat.run()
    }

    override fun onPause() {
        foregroundHandler.removeCallbacks(foregroundHeartbeat)
        setAppForeground(false)
        super.onPause()
    }

    private fun setAppForeground(foreground: Boolean) {
        getSharedPreferences(
            MotionMonitoringService.PREFERENCES,
            MODE_PRIVATE
        ).edit()
            .putBoolean(MotionMonitoringService.KEY_APP_FOREGROUND, foreground)
            .putLong(
                MotionMonitoringService.KEY_APP_FOREGROUND_AT,
                System.currentTimeMillis()
            )
            .apply()
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, channelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "start" -> requestStartPermission(
                        result,
                        call.arguments as? Map<*, *> ?: emptyMap<String, Any>()
                    )
                    "stop" -> {
                        getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        ).edit()
                            .putBoolean(
                                MotionMonitoringService.KEY_MONITORING_ENABLED,
                                false
                            )
                            .apply()
                        stopService(Intent(this, MotionMonitoringService::class.java))
                        result.success(null)
                    }
                    "clearSubmissionConfig" -> {
                        try {
                            BackgroundSubmissionStore.clear(this)
                            result.success(null)
                        } catch (error: Exception) {
                            result.error(
                                "background_config_clear_failed",
                                "Could not clear the secure background submission configuration.",
                                error.javaClass.simpleName
                            )
                        }
                    }
                    "configureSubmission" -> {
                        try {
                            val arguments = call.arguments as? Map<*, *>
                                ?: emptyMap<String, Any>()
                            val configured = configureSubmission(arguments)
                            val monitoringRunning = getSharedPreferences(
                                MotionMonitoringService.PREFERENCES,
                                MODE_PRIVATE
                            ).getBoolean(MotionMonitoringService.KEY_RUNNING, false)
                            if (configured && monitoringRunning) {
                                startService(
                                    Intent(this, MotionMonitoringService::class.java)
                                        .setAction(
                                            MotionMonitoringService.ACTION_RETRY_SUBMISSION
                                        )
                                )
                            }
                            result.success(configured)
                        } catch (error: Exception) {
                            result.error(
                                "background_config_save_failed",
                                "Could not securely configure background incident reporting.",
                                error.javaClass.simpleName
                            )
                        }
                    }
                    "isRunning" -> result.success(
                        getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        ).getBoolean(MotionMonitoringService.KEY_RUNNING, false)
                    )
                    "isEnabled" -> result.success(
                        getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        ).getBoolean(
                            MotionMonitoringService.KEY_MONITORING_ENABLED,
                            false
                        )
                    )
                    "isSubmissionConfigured" -> {
                        try {
                            result.success(BackgroundSubmissionStore.read(this) != null)
                        } catch (error: Exception) {
                            result.error(
                                "background_config_read_failed",
                                "Could not read the secure background submission configuration.",
                                error.javaClass.simpleName
                            )
                        }
                    }
                    "consumeDetection" -> {
                        val preferences = getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        )
                        val detected = preferences.getBoolean(
                            MotionMonitoringService.KEY_IMPACT_DETECTED,
                            false
                        )
                        val resultMap = if (detected) {
                            mapOf(
                                "timestamp" to preferences.getLong(
                                    MotionMonitoringService.KEY_IMPACT_TIMESTAMP,
                                    System.currentTimeMillis()
                                ),
                                "acceleration" to preferences.getFloat(
                                    MotionMonitoringService.KEY_IMPACT_ACCELERATION,
                                    0f
                                ).toDouble(),
                                "rotation" to preferences.getFloat(
                                    MotionMonitoringService.KEY_IMPACT_ROTATION,
                                    0f
                                ).toDouble(),
                                "clientRequestId" to preferences.getString(
                                    MotionMonitoringService.KEY_CLIENT_REQUEST_ID,
                                    null
                                ),
                                "incidentId" to preferences.getInt(
                                    MotionMonitoringService.KEY_INCIDENT_ID,
                                    0
                                ).takeIf { it > 0 },
                                "verificationExpiresAt" to preferences.getString(
                                    MotionMonitoringService.KEY_VERIFICATION_EXPIRES_AT,
                                    null
                                ),
                                "submissionError" to preferences.getString(
                                    MotionMonitoringService.KEY_SUBMISSION_ERROR,
                                    null
                                )
                            )
                        } else {
                            null
                        }
                        result.success(resultMap)
                    }
                    "clearDetection" -> {
                        val preferences = getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        )
                        val editor = preferences.edit()
                            .putBoolean(MotionMonitoringService.KEY_IMPACT_DETECTED, false)
                        if (!preferences.getBoolean(
                                MotionMonitoringService.KEY_CANCEL_REQUESTED,
                                false
                            )
                        ) {
                            editor.remove(MotionMonitoringService.KEY_INCIDENT_ID)
                                .remove(MotionMonitoringService.KEY_VERIFICATION_EXPIRES_AT)
                                .remove(MotionMonitoringService.KEY_SUBMISSION_ERROR)
                                .remove(MotionMonitoringService.KEY_CLIENT_REQUEST_ID)
                                .remove(MotionMonitoringService.KEY_REQUEST_LATITUDE)
                                .remove(MotionMonitoringService.KEY_REQUEST_LONGITUDE)
                        }
                        editor.apply()
                        result.success(null)
                    }
                    "cancelPendingDetection" -> {
                        val preferences = getSharedPreferences(
                            MotionMonitoringService.PREFERENCES,
                            MODE_PRIVATE
                        )
                        val hasServerRequest =
                            preferences.getInt(MotionMonitoringService.KEY_INCIDENT_ID, 0) > 0 ||
                                preferences.getBoolean(
                                    MotionMonitoringService.KEY_SUBMISSION_IN_FLIGHT,
                                    false
                                )
                        if (hasServerRequest) {
                            val cancellationSaved = preferences.edit()
                                .putBoolean(MotionMonitoringService.KEY_CANCEL_REQUESTED, true)
                                .putBoolean(MotionMonitoringService.KEY_IMPACT_DETECTED, false)
                                .commit()
                            if (!cancellationSaved) {
                                result.error(
                                    "background_cancellation_persist_failed",
                                    "Could not safely persist the cancellation request.",
                                    null
                                )
                                return@setMethodCallHandler
                            }
                            if (preferences.getBoolean(MotionMonitoringService.KEY_RUNNING, false)) {
                                try {
                                    startService(
                                        Intent(this, MotionMonitoringService::class.java)
                                            .setAction(
                                                MotionMonitoringService.ACTION_CANCEL_PENDING
                                            )
                                        )
                                } catch (error: RuntimeException) {
                                    result.error(
                                        "background_cancellation_schedule_failed",
                                        "Could not schedule server cancellation reconciliation.",
                                        error.javaClass.simpleName
                                    )
                                    return@setMethodCallHandler
                                }
                            }
                        } else {
                            val cancellationCleared = preferences.edit()
                                .putBoolean(MotionMonitoringService.KEY_IMPACT_DETECTED, false)
                                .remove(MotionMonitoringService.KEY_INCIDENT_ID)
                                .remove(MotionMonitoringService.KEY_VERIFICATION_EXPIRES_AT)
                                .remove(MotionMonitoringService.KEY_SUBMISSION_ERROR)
                                .remove(MotionMonitoringService.KEY_CLIENT_REQUEST_ID)
                                .remove(MotionMonitoringService.KEY_REQUEST_LATITUDE)
                                .remove(MotionMonitoringService.KEY_REQUEST_LONGITUDE)
                                .commit()
                            if (!cancellationCleared) {
                                result.error(
                                    "background_detection_clear_failed",
                                    "Could not safely clear the local detection.",
                                    null
                                )
                                return@setMethodCallHandler
                            }
                        }
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun requestStartPermission(
        result: MethodChannel.Result,
        arguments: Map<*, *>
    ) {
        if (
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            if (pendingStartResult != null) {
                result.error("permission_pending", "Notification permission is pending.", null)
                return
            }
            pendingStartResult = result
            pendingStartArguments = arguments
            requestPermissions(
                arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                notificationPermissionRequest
            )
            return
        }
        startMonitoringService(result, arguments)
    }

    private fun startMonitoringService(
        result: MethodChannel.Result,
        arguments: Map<*, *>?
    ) {
        try {
            configureSubmission(arguments ?: emptyMap<String, Any>())
            val intent = Intent(this, MotionMonitoringService::class.java)
                .setAction(MotionMonitoringService.ACTION_START)
            arguments?.get("sampleIntervalUs")?.let {
                intent.putExtra(MotionMonitoringService.EXTRA_SAMPLE_INTERVAL_US, (it as Number).toInt())
            }
            arguments?.get("impactThreshold")?.let {
                intent.putExtra(MotionMonitoringService.EXTRA_IMPACT_THRESHOLD, (it as Number).toFloat())
            }
            arguments?.get("combinedThreshold")?.let {
                intent.putExtra(MotionMonitoringService.EXTRA_COMBINED_THRESHOLD, (it as Number).toFloat())
            }
            arguments?.get("rotationThreshold")?.let {
                intent.putExtra(MotionMonitoringService.EXTRA_ROTATION_THRESHOLD, (it as Number).toFloat())
            }
            arguments?.get("demoMode")?.let {
                intent.putExtra(MotionMonitoringService.EXTRA_DEMO_MODE, it as Boolean)
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent)
            } else {
                startService(intent)
            }
            result.success(null)
        } catch (error: RuntimeException) {
            result.error(
                "foreground_service_start_failed",
                "Android could not start the monitoring notification service.",
                error.javaClass.simpleName
            )
        }
    }

    private fun configureSubmission(arguments: Map<*, *>): Boolean {
        val accessToken = arguments["accessToken"] as? String
        val incidentEndpoint = arguments["incidentEndpoint"] as? String
        if (
            !accessToken.isNullOrBlank() &&
            !incidentEndpoint.isNullOrBlank() &&
            incidentEndpoint.startsWith("https://", ignoreCase = true)
        ) {
            BackgroundSubmissionStore.save(this, accessToken, incidentEndpoint)
            return true
        }
        BackgroundSubmissionStore.clear(this)
        return false
    }

    @Deprecated("Deprecated in Android")
    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != notificationPermissionRequest) return
        val result = pendingStartResult ?: return
        pendingStartResult = null
        val arguments = pendingStartArguments
        pendingStartArguments = null
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
            startMonitoringService(result, arguments)
        } else {
            result.error(
                "notification_permission_denied",
                "Allow notifications to use visible background motion monitoring.",
                null
            )
        }

    }

    companion object {
        private const val FOREGROUND_HEARTBEAT_MS = 5_000L
    }
}
