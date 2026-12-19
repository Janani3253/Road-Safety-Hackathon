package com.example.rescuelpulse_ai

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build

class MonitoringBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != Intent.ACTION_BOOT_COMPLETED) return
        val preferences = context.getSharedPreferences(
            MotionMonitoringService.PREFERENCES,
            Context.MODE_PRIVATE
        )
        if (!preferences.getBoolean(
                MotionMonitoringService.KEY_MONITORING_ENABLED,
                false
            )
        ) {
            return
        }

        val serviceIntent = Intent(context, MotionMonitoringService::class.java)
            .setAction(MotionMonitoringService.ACTION_START)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(serviceIntent)
            } else {
                context.startService(serviceIntent)
            }
        } catch (_: RuntimeException) {
            preferences.edit()
                .putBoolean(MotionMonitoringService.KEY_RUNNING, false)
                .putString(
                    MotionMonitoringService.KEY_SUBMISSION_ERROR,
                    "foreground_service_restart_unavailable"
                )
                .apply()
        }
    }
}
