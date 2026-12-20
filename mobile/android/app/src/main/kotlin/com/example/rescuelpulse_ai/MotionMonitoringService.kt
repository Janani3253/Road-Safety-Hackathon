package com.example.rescuelpulse_ai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import org.json.JSONObject
import java.net.URL
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.HttpsURLConnection
import kotlin.math.sqrt

class MotionMonitoringService : Service(), SensorEventListener {
    private enum class CancellationResult {
        CANCELLED,
        RETRY,
        NOT_CANCELLABLE,
    }

    private lateinit var sensorManager: SensorManager
    private lateinit var locationManager: LocationManager
    private lateinit var submissionExecutor: ScheduledExecutorService
    private var accelerometer: Sensor? = null
    private var gyroscope: Sensor? = null
    private var sampleIntervalUs = 100_000
    private var gravityX = 0f
    private var gravityY = 0f
    private var gravityZ = 0f
    private var latestLinearAcceleration = 0f
    private var latestRotation = 0f
    private var lastAccelerationAt = 0L
    private var lastImpactAt = 0L
    private var peakAcceleration = 0f
    private var peakRotation = 0f
    private var impactThreshold = 24f
    private var combinedAccelerationThreshold = 12f
    private var rotationThreshold = 3f
    private var demoMode = false
    private var wakeLock: PowerManager.WakeLock? = null
    @Volatile
    private var latestLocation: Location? = null
    private val submissionInProgress = AtomicBoolean(false)
    private val locationListener = object : LocationListener {
        override fun onLocationChanged(location: Location) {
            if (location.provider != LocationManager.GPS_PROVIDER ||
                !location.accuracy.isFinite() ||
                location.accuracy > MAX_LOCATION_ACCURACY_METERS
            ) {
                return
            }
            latestLocation = location
            if (getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                    .getBoolean(KEY_CANCEL_REQUESTED, false)
            ) {
                scheduleCancellationRetry(0)
            } else if (hasPendingImpact()) {
                schedulePendingSubmission(0)
            }
        }

        override fun onProviderEnabled(provider: String) = Unit
        override fun onProviderDisabled(provider: String) = Unit
    }

    override fun onCreate() {
        super.onCreate()
        sensorManager = getSystemService(SENSOR_SERVICE) as SensorManager
        locationManager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        submissionExecutor = Executors.newSingleThreadScheduledExecutor()
        accelerometer = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        gyroscope = sensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_MONITORING_ENABLED, false)
                .apply()
            stopSelf()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_RETRY_SUBMISSION) {
            if (getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                    .getBoolean(KEY_CANCEL_REQUESTED, false)
            ) {
                scheduleCancellationRetry(0)
            } else {
                schedulePendingSubmission(0)
            }
            return START_STICKY
        }
        if (intent?.action == ACTION_CANCEL_PENDING) {
            scheduleCancellationRetry(0)
            return START_STICKY
        }
        sampleIntervalUs = intent?.getIntExtra(
            EXTRA_SAMPLE_INTERVAL_US,
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .getInt(KEY_SAMPLE_INTERVAL_US, sampleIntervalUs)
        ) ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .getInt(KEY_SAMPLE_INTERVAL_US, sampleIntervalUs)
        impactThreshold = intent?.getFloatExtra(
            EXTRA_IMPACT_THRESHOLD,
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .getFloat(KEY_IMPACT_THRESHOLD, impactThreshold)
        ) ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .getFloat(KEY_IMPACT_THRESHOLD, impactThreshold)
        combinedAccelerationThreshold = intent?.getFloatExtra(
            EXTRA_COMBINED_THRESHOLD,
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .getFloat(KEY_COMBINED_THRESHOLD, combinedAccelerationThreshold)
        ) ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .getFloat(KEY_COMBINED_THRESHOLD, combinedAccelerationThreshold)
        rotationThreshold = intent?.getFloatExtra(
            EXTRA_ROTATION_THRESHOLD,
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .getFloat(KEY_ROTATION_THRESHOLD, rotationThreshold)
        ) ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .getFloat(KEY_ROTATION_THRESHOLD, rotationThreshold)
        demoMode = intent?.getBooleanExtra(
            EXTRA_DEMO_MODE,
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .getBoolean(KEY_DEMO_MODE, demoMode)
        ) ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .getBoolean(KEY_DEMO_MODE, demoMode)
        getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .edit()
            .putInt(KEY_SAMPLE_INTERVAL_US, sampleIntervalUs)
            .putFloat(KEY_IMPACT_THRESHOLD, impactThreshold)
            .putFloat(KEY_COMBINED_THRESHOLD, combinedAccelerationThreshold)
            .putFloat(KEY_ROTATION_THRESHOLD, rotationThreshold)
            .putBoolean(KEY_DEMO_MODE, demoMode)
            .apply()
        startInForeground()

        if (accelerometer == null || gyroscope == null) {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_RUNNING, false)
                .putBoolean(KEY_MONITORING_ENABLED, false)
                .apply()
            stopSelf()
            return START_NOT_STICKY
        }
        startLocationUpdates()
        val accelerationStarted = sensorManager.registerListener(
            this,
            accelerometer,
            sampleIntervalUs
        )
        val rotationStarted = sensorManager.registerListener(
            this,
            gyroscope,
            sampleIntervalUs
        )
        if (!accelerationStarted || !rotationStarted) {
            sensorManager.unregisterListener(this)
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_RUNNING, false)
                .putBoolean(KEY_MONITORING_ENABLED, false)
                .apply()
            stopSelf()
            return START_NOT_STICKY
        }
        try {
            val powerManager = getSystemService(POWER_SERVICE) as PowerManager
            wakeLock = powerManager.newWakeLock(
                PowerManager.PARTIAL_WAKE_LOCK,
                "RescuePulse:MotionMonitoring"
            ).apply {
                setReferenceCounted(false)
                acquire()
            }
        } catch (_: RuntimeException) {
            sensorManager.unregisterListener(this)
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_RUNNING, false)
                .putBoolean(KEY_MONITORING_ENABLED, false)
                .apply()
            stopSelf()
            return START_NOT_STICKY
        }
        getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_RUNNING, true)
            .putBoolean(KEY_MONITORING_ENABLED, true)
            .apply()
        if (hasPendingImpact()) schedulePendingSubmission(0)
        return START_STICKY
    }

    private fun startInForeground() {
        val notification = buildNotification("Motion sensors are active.")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE or
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    private fun buildNotification(message: String): Notification {
        val openIntent = packageManager.getLaunchIntentForPackage(packageName)
            ?: Intent(this, MainActivity::class.java)
        val openPendingIntent = PendingIntent.getActivity(
            this,
            1,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val stopIntent = Intent(this, MotionMonitoringService::class.java)
            .setAction(ACTION_STOP)
        val stopPendingIntent = PendingIntent.getService(
            this,
            2,
            stopIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setContentTitle("RescuePulse motion monitoring")
            .setContentText(message)
            .setCategory(Notification.CATEGORY_SERVICE)
            .setOngoing(true)
            .setContentIntent(openPendingIntent)
            .addAction(
                android.R.drawable.ic_media_pause,
                "Stop monitoring",
                stopPendingIntent
            )
            .build()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Motion monitoring",
            NotificationManager.IMPORTANCE_LOW
        ).apply {
            description = "Ongoing notice while you have motion monitoring enabled."
        }
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(channel)
    }

    override fun onSensorChanged(event: SensorEvent?) {
        if (event == null) return
        val now = System.currentTimeMillis()
        if (event.sensor.type == Sensor.TYPE_ACCELEROMETER) {
            val alpha = 0.8f
            gravityX = alpha * gravityX + (1f - alpha) * event.values[0]
            gravityY = alpha * gravityY + (1f - alpha) * event.values[1]
            gravityZ = alpha * gravityZ + (1f - alpha) * event.values[2]
            val x = event.values[0] - gravityX
            val y = event.values[1] - gravityY
            val z = event.values[2] - gravityZ
            latestLinearAcceleration = sqrt(x * x + y * y + z * z)
            peakAcceleration = maxOf(peakAcceleration, latestLinearAcceleration)
            lastAccelerationAt = now
            maybeNotifyPotentialImpact(now)
        } else if (event.sensor.type == Sensor.TYPE_GYROSCOPE) {
            val x = event.values[0]
            val y = event.values[1]
            val z = event.values[2]
            latestRotation = sqrt(x * x + y * y + z * z)
            peakRotation = maxOf(peakRotation, latestRotation)
            maybeNotifyPotentialImpact(now)
        }
    }

    private fun isAppForeground(now: Long): Boolean {
        val preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
        return preferences.getBoolean(KEY_APP_FOREGROUND, false) &&
            now - preferences.getLong(KEY_APP_FOREGROUND_AT, 0L) <=
            FOREGROUND_HEARTBEAT_STALE_MS
    }

    private fun maybeNotifyPotentialImpact(now: Long) {
        if (isAppForeground(now)) return
        if (now - lastImpactAt < IMPACT_COOLDOWN_MS) return
        if (now - lastAccelerationAt > RECENT_SAMPLE_MS) return
        val preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
        if (preferences.getBoolean(KEY_IMPACT_DETECTED, false) ||
            preferences.getBoolean(KEY_CANCEL_REQUESTED, false) ||
            preferences.getBoolean(KEY_SUBMISSION_IN_FLIGHT, false)
        ) {
            return
        }

        val strongImpact = latestLinearAcceleration >= impactThreshold
        val combinedImpact =
            latestLinearAcceleration >= combinedAccelerationThreshold &&
                latestRotation >= rotationThreshold
        if (!strongImpact && !combinedImpact) return

        lastImpactAt = now
        preferences.edit()
            .putBoolean(KEY_IMPACT_DETECTED, true)
            .putLong(KEY_IMPACT_TIMESTAMP, now)
            .putFloat(KEY_IMPACT_ACCELERATION, peakAcceleration)
            .putFloat(KEY_IMPACT_ROTATION, peakRotation)
            .putString(KEY_CLIENT_REQUEST_ID, UUID.randomUUID().toString())
            .putBoolean(KEY_CANCEL_REQUESTED, false)
            .putBoolean(KEY_SUBMISSION_IN_FLIGHT, false)
            .remove(KEY_INCIDENT_ID)
            .remove(KEY_VERIFICATION_EXPIRES_AT)
            .remove(KEY_SUBMISSION_ERROR)
            .remove(KEY_REQUEST_LATITUDE)
            .remove(KEY_REQUEST_LONGITUDE)
            .apply()
        val notificationManager = getSystemService(NotificationManager::class.java)
        notificationManager.notify(
            NOTIFICATION_ID,
            buildNotification("Possible impact detected. Submitting a verification report.")
        )
        schedulePendingSubmission(0)
        peakAcceleration = 0f
        peakRotation = 0f
    }

    private fun startLocationUpdates() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            updateNotification("Location permission is needed for background incident reporting.")
            return
        }
        try {
            locationManager.removeUpdates(locationListener)
            latestLocation =
                locationManager.getLastKnownLocation(LocationManager.GPS_PROVIDER)
            locationManager.requestLocationUpdates(
                LocationManager.GPS_PROVIDER,
                LOCATION_UPDATE_INTERVAL_MS,
                LOCATION_UPDATE_DISTANCE_METERS,
                locationListener,
                Looper.getMainLooper()
            )
        } catch (_: SecurityException) {
            updateNotification("Background GPS permission is unavailable.")
        } catch (_: IllegalArgumentException) {
            updateNotification("GPS provider is unavailable on this device.")
        }
    }

    private fun updateNotification(message: String) {
        getSystemService(NotificationManager::class.java)
            .notify(NOTIFICATION_ID, buildNotification(message))
    }

    private fun hasPendingImpact(): Boolean {
        val preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
        return preferences.getBoolean(KEY_IMPACT_DETECTED, false) &&
            !preferences.getBoolean(KEY_CANCEL_REQUESTED, false) &&
            preferences.getInt(KEY_INCIDENT_ID, 0) == 0
    }

    private fun schedulePendingSubmission(delaySeconds: Long) {
        if (!hasPendingImpact() || submissionInProgress.get()) return
        submissionExecutor.schedule(
            { submitPendingIncident() },
            delaySeconds,
            TimeUnit.SECONDS
        )
    }

    private fun submitPendingIncident() {
        if (!submissionInProgress.compareAndSet(false, true)) return
        if (!hasPendingImpact()) {
            submissionInProgress.set(false)
            return
        }
        try {
            val preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            val config = BackgroundSubmissionStore.read(this)
            if (config == null) {
                preferences.edit()
                    .putString(KEY_SUBMISSION_ERROR, "secure_background_configuration_unavailable")
                    .apply()
                updateNotification("Open the app to submit the possible-impact report.")
                return
            }
            val requestId = preferences.getString(KEY_CLIENT_REQUEST_ID, null)
                ?: UUID.randomUUID().toString().also {
                    preferences.edit().putString(KEY_CLIENT_REQUEST_ID, it).commit()
                }
            val now = System.currentTimeMillis()
            val location = latestLocation?.takeIf {
                val age = now - it.time
                age in 0..MAX_LOCATION_AGE_MS &&
                    it.latitude.isFinite() && it.longitude.isFinite()
            }
            if (location == null) {
                updateNotification("Waiting for a recent GPS fix before submitting the report.")
                enqueueSubmissionRetry()
                return
            }

            val (token, endpoint) = config
            check(
                preferences.edit()
                    .putString(KEY_REQUEST_LATITUDE, location.latitude.toString())
                    .putString(KEY_REQUEST_LONGITUDE, location.longitude.toString())
                    .putBoolean(KEY_SUBMISSION_IN_FLIGHT, true)
                    .commit()
            ) { "Could not persist the pending incident request." }
            if (preferences.getBoolean(KEY_CANCEL_REQUESTED, false) ||
                !preferences.getBoolean(KEY_IMPACT_DETECTED, false)
            ) {
                return
            }
            val endpointUri = Uri.parse(endpoint)
            if (endpointUri.scheme != "https" || endpointUri.host.isNullOrBlank()) {
                preferences.edit()
                    .putString(KEY_SUBMISSION_ERROR, "https_endpoint_required")
                    .apply()
                updateNotification("Background reporting requires a trusted HTTPS backend.")
                return
            }

            val connection = URL(endpoint).openConnection() as HttpsURLConnection
            connection.requestMethod = "POST"
            connection.connectTimeout = NETWORK_TIMEOUT_MS
            connection.readTimeout = NETWORK_TIMEOUT_MS
            connection.instanceFollowRedirects = false
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("Authorization", "Bearer $token")
            val payload = JSONObject()
                .put("latitude", location.latitude)
                .put("longitude", location.longitude)
                .put("detection_source", "mobile_sensor")
                .put("client_request_id", "background_$requestId")
                .put(
                    "notes",
                    (if (demoMode) "[DEMO ONLY] " else "") +
                        "Potential impact detected by Android foreground motion monitoring. " +
                        "A user response is required within the server verification window."
                )
            connection.outputStream.use { output ->
                output.write(payload.toString().toByteArray(Charsets.UTF_8))
            }
            val responseCode = connection.responseCode
            val responseStream = if (responseCode in 200..299) {
                connection.inputStream
            } else {
                connection.errorStream
            }
            val responseText =
                responseStream?.bufferedReader()?.use { it.readText() }.orEmpty()
            connection.disconnect()
            if (responseCode in 200..299) {
                val response = JSONObject(responseText)
                val incidentId = response.optInt("id", 0)
                if (incidentId <= 0) {
                    throw IllegalStateException("Backend incident response omitted its ID.")
                }
                val expiresAt = response.optString("verification_expires_at")
                    .takeIf { it.isNotBlank() }
                check(
                    preferences.edit()
                        .putInt(KEY_INCIDENT_ID, incidentId)
                        .putString(KEY_VERIFICATION_EXPIRES_AT, expiresAt)
                        .remove(KEY_SUBMISSION_ERROR)
                        .commit()
                ) { "Could not persist the server incident receipt." }
                if (preferences.getBoolean(KEY_CANCEL_REQUESTED, false)) {
                    when (cancelIncidentOnServer(endpoint, token, incidentId)) {
                        CancellationResult.CANCELLED -> clearPendingIncident()
                        CancellationResult.RETRY ->
                            updateNotification("Safe cancellation is pending server confirmation.")
                        CancellationResult.NOT_CANCELLABLE -> {
                            preferences.edit()
                                .putBoolean(KEY_CANCEL_REQUESTED, false)
                                .apply()
                            updateNotification(
                                "The server no longer allows cancellation. Open the app to review."
                            )
                        }
                    }
                } else {
                    updateNotification("Verification report created. Open the app to respond.")
                }
            } else {
                val permanentFailure = responseCode in 400..499
                preferences.edit()
                    .putString(KEY_SUBMISSION_ERROR, "background_http_$responseCode")
                    .apply()
                updateNotification(
                    if (permanentFailure) {
                        "Background report was rejected. Open the app to review."
                    } else {
                        "Background report could not reach the server; retrying."
                    }
                )
                if (permanentFailure &&
                    preferences.getBoolean(KEY_CANCEL_REQUESTED, false)
                ) {
                    clearPendingIncident()
                    updateNotification(
                        "The report was rejected; no server incident was created."
                    )
                } else if (!permanentFailure) {
                    enqueueSubmissionRetry()
                }
            }
        } catch (_: Exception) {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putString(KEY_SUBMISSION_ERROR, "background_submission_unavailable")
                .apply()
            if (getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                    .getBoolean(KEY_CANCEL_REQUESTED, false)
            ) {
                updateNotification("Safe cancellation is pending server confirmation.")
            } else {
                updateNotification("Background report could not be submitted; retrying.")
                enqueueSubmissionRetry()
            }
        } finally {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_SUBMISSION_IN_FLIGHT, false)
                .apply()
            submissionInProgress.set(false)
            if (getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                    .getBoolean(KEY_CANCEL_REQUESTED, false)
            ) {
                scheduleCancellationRetry(RETRY_INTERVAL_SECONDS)
            }
        }
    }

    private fun scheduleCancellationRetry(delaySeconds: Long) {
        if (submissionInProgress.get()) return
        submissionExecutor.schedule(
            { reconcilePendingCancellation() },
            delaySeconds,
            TimeUnit.SECONDS
        )
    }

    private fun reconcilePendingCancellation() {
        if (!submissionInProgress.compareAndSet(false, true)) return
        val preferences = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
        var retryCancellation = true
        try {
            if (!preferences.getBoolean(KEY_CANCEL_REQUESTED, false)) return
            val config = BackgroundSubmissionStore.read(this)
            if (config == null) {
                retryCancellation = false
                updateNotification("Open the app to complete safe cancellation.")
                return
            }
            val (token, endpoint) = config
            var incidentId = preferences.getInt(KEY_INCIDENT_ID, 0)
            if (incidentId <= 0) {
                val latitude = preferences.getString(KEY_REQUEST_LATITUDE, null)
                    ?.toDoubleOrNull()
                val longitude = preferences.getString(KEY_REQUEST_LONGITUDE, null)
                    ?.toDoubleOrNull()
                if (latitude == null || longitude == null) {
                    clearPendingIncident()
                    return
                }
                val requestId = preferences.getString(KEY_CLIENT_REQUEST_ID, null)
                    ?: throw IllegalStateException("Pending request ID is unavailable.")
                val createConnection =
                    URL(endpoint).openConnection() as HttpsURLConnection
                createConnection.requestMethod = "POST"
                createConnection.connectTimeout = NETWORK_TIMEOUT_MS
                createConnection.readTimeout = NETWORK_TIMEOUT_MS
                createConnection.instanceFollowRedirects = false
                createConnection.doOutput = true
                createConnection.setRequestProperty("Content-Type", "application/json")
                createConnection.setRequestProperty("Authorization", "Bearer $token")
                val payload = JSONObject()
                    .put("latitude", latitude)
                    .put("longitude", longitude)
                    .put("detection_source", "mobile_sensor")
                    .put("client_request_id", "background_$requestId")
                    .put(
                        "notes",
                        (if (demoMode) "[DEMO ONLY] " else "") +
                            "Potential impact detected by Android foreground motion monitoring."
                    )
                createConnection.outputStream.use { output ->
                    output.write(payload.toString().toByteArray(Charsets.UTF_8))
                }
                val responseCode = createConnection.responseCode
                val responseStream = if (responseCode in 200..299) {
                    createConnection.inputStream
                } else {
                    createConnection.errorStream
                }
                val responseText =
                    responseStream?.bufferedReader()?.use { it.readText() }.orEmpty()
                createConnection.disconnect()
                if (responseCode in 400..499) {
                    retryCancellation = false
                    clearPendingIncident()
                    updateNotification(
                        "The report was rejected; no server incident was created."
                    )
                    return
                }
                if (responseCode !in 200..299) {
                    updateNotification("Safe cancellation is pending server confirmation.")
                    return
                }
                incidentId = JSONObject(responseText).optInt("id", 0)
                check(incidentId > 0) { "Backend incident response omitted its ID." }
                preferences.edit().putInt(KEY_INCIDENT_ID, incidentId).commit()
            }
            when (cancelIncidentOnServer(endpoint, token, incidentId)) {
                CancellationResult.CANCELLED -> clearPendingIncident()
                CancellationResult.RETRY ->
                    updateNotification("Safe cancellation is pending server confirmation.")
                CancellationResult.NOT_CANCELLABLE -> {
                    retryCancellation = false
                    preferences.edit().putBoolean(KEY_CANCEL_REQUESTED, false).apply()
                    updateNotification(
                        "The server no longer allows cancellation. Open the app to review."
                    )
                }
            }
        } catch (_: Exception) {
            updateNotification("Safe cancellation is pending server confirmation.")
        } finally {
            submissionInProgress.set(false)
            if (retryCancellation &&
                preferences.getBoolean(KEY_CANCEL_REQUESTED, false)
            ) {
                scheduleCancellationRetry(RETRY_INTERVAL_SECONDS)
            }
        }
    }

    private fun cancelIncidentOnServer(
        endpoint: String,
        token: String,
        incidentId: Int
    ): CancellationResult {
        val connection =
            URL("${endpoint.trimEnd('/')}/$incidentId/cancel")
                .openConnection() as HttpsURLConnection
        connection.requestMethod = "POST"
        connection.connectTimeout = NETWORK_TIMEOUT_MS
        connection.readTimeout = NETWORK_TIMEOUT_MS
        connection.instanceFollowRedirects = false
        connection.setRequestProperty("Authorization", "Bearer $token")
        val responseCode = connection.responseCode
        val responseStream = if (responseCode in 200..299) {
            connection.inputStream
        } else {
            connection.errorStream
        }
        val responseText =
            responseStream?.bufferedReader()?.use { it.readText() }.orEmpty()
        connection.disconnect()
        if (responseCode in 200..299) {
            val status = JSONObject(responseText).optString("verification_status")
            return if (status == "cancelled") {
                CancellationResult.CANCELLED
            } else {
                CancellationResult.NOT_CANCELLABLE
            }
        }
        return if (responseCode in 400..499) {
            CancellationResult.NOT_CANCELLABLE
        } else {
            CancellationResult.RETRY
        }
    }

    private fun clearPendingIncident() {
        getSharedPreferences(PREFERENCES, MODE_PRIVATE).edit()
            .putBoolean(KEY_IMPACT_DETECTED, false)
            .putBoolean(KEY_CANCEL_REQUESTED, false)
            .putBoolean(KEY_SUBMISSION_IN_FLIGHT, false)
            .remove(KEY_INCIDENT_ID)
            .remove(KEY_VERIFICATION_EXPIRES_AT)
            .remove(KEY_SUBMISSION_ERROR)
            .remove(KEY_CLIENT_REQUEST_ID)
            .remove(KEY_REQUEST_LATITUDE)
            .remove(KEY_REQUEST_LONGITUDE)
            .apply()
    }

    private fun enqueueSubmissionRetry() {
        submissionExecutor.schedule(
            { submitPendingIncident() },
            RETRY_INTERVAL_SECONDS,
            TimeUnit.SECONDS
        )
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    override fun onDestroy() {
        sensorManager.unregisterListener(this)
        try {
            locationManager.removeUpdates(locationListener)
        } catch (_: SecurityException) {
            // Permission may have been revoked while the service was active.
        }
        submissionExecutor.shutdownNow()
        wakeLock?.let {
            if (it.isHeld) it.release()
        }
        wakeLock = null
        getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_RUNNING, false)
            .apply()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            stopForeground(STOP_FOREGROUND_REMOVE)
        } else {
            @Suppress("DEPRECATION")
            stopForeground(true)
        }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val ACTION_START = "com.example.rescuelpulse_ai.START_MONITORING"
        const val ACTION_STOP = "com.example.rescuelpulse_ai.STOP_MONITORING"
        const val ACTION_RETRY_SUBMISSION =
            "com.example.rescuelpulse_ai.RETRY_BACKGROUND_SUBMISSION"
        const val ACTION_CANCEL_PENDING =
            "com.example.rescuelpulse_ai.CANCEL_PENDING_INCIDENT"
        const val PREFERENCES = "rescuelpulse_background_monitoring"
        const val KEY_RUNNING = "running"
        const val KEY_MONITORING_ENABLED = "monitoring_enabled"
        const val KEY_IMPACT_DETECTED = "impact_detected"
        const val KEY_IMPACT_TIMESTAMP = "impact_timestamp"
        const val KEY_IMPACT_ACCELERATION = "impact_acceleration"
        const val KEY_IMPACT_ROTATION = "impact_rotation"
        const val KEY_CLIENT_REQUEST_ID = "client_request_id"
        const val KEY_INCIDENT_ID = "incident_id"
        const val KEY_VERIFICATION_EXPIRES_AT = "verification_expires_at"
        const val KEY_SUBMISSION_ERROR = "submission_error"
        const val KEY_CANCEL_REQUESTED = "cancel_requested"
        const val KEY_SUBMISSION_IN_FLIGHT = "submission_in_flight"
        const val KEY_REQUEST_LATITUDE = "request_latitude"
        const val KEY_REQUEST_LONGITUDE = "request_longitude"
        const val KEY_APP_FOREGROUND = "app_foreground"
        const val KEY_APP_FOREGROUND_AT = "app_foreground_at"
        private const val KEY_SAMPLE_INTERVAL_US = "sample_interval_us"
        private const val KEY_IMPACT_THRESHOLD = "impact_threshold"
        private const val KEY_COMBINED_THRESHOLD = "combined_threshold"
        private const val KEY_ROTATION_THRESHOLD = "rotation_threshold"
        private const val KEY_DEMO_MODE = "demo_mode"
        const val EXTRA_SAMPLE_INTERVAL_US = "sample_interval_us"
        const val EXTRA_IMPACT_THRESHOLD = "impact_threshold"
        const val EXTRA_COMBINED_THRESHOLD = "combined_threshold"
        const val EXTRA_ROTATION_THRESHOLD = "rotation_threshold"
        const val EXTRA_DEMO_MODE = "demo_mode"

        private const val CHANNEL_ID = "rescuelpulse_motion_monitoring"
        private const val NOTIFICATION_ID = 8601
        private const val IMPACT_COOLDOWN_MS = 120_000L
        private const val RECENT_SAMPLE_MS = 1_000L
        private const val LOCATION_UPDATE_INTERVAL_MS = 10_000L
        private const val LOCATION_UPDATE_DISTANCE_METERS = 10f
        private const val MAX_LOCATION_AGE_MS = 120_000L
        private const val MAX_LOCATION_ACCURACY_METERS = 100f
        private const val RETRY_INTERVAL_SECONDS = 15L
        private const val NETWORK_TIMEOUT_MS = 10_000
        private const val FOREGROUND_HEARTBEAT_STALE_MS = 15_000L
    }
}
