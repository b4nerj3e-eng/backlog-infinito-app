package dev.backloginfinito.app

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import dev.backloginfinito.app.data.Api
import dev.backloginfinito.app.data.Prefs
import dev.backloginfinito.app.platform.AndroidPlatform
import dev.backloginfinito.app.ui.fmtMoney
import java.util.concurrent.TimeUnit

/**
 * Cada pocas horas mira las ofertas de la wishlist y avisa de los juegos que acaban
 * de llegar a su mínimo histórico. Cada juego avisa una vez por precio: si sube y
 * vuelve a bajar al mínimo, avisa de nuevo.
 */
class DealsWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
  override suspend fun doWork(): Result {
    AndroidPlatform.context = applicationContext
    val prefs = Prefs()
    if (!prefs.configured) return Result.success()
    val api = Api(prefs.serverUrl, prefs.token)
    val games =
      try {
        api.deals().games
      } catch (e: Exception) {
        api.close()
        return Result.retry()
      }
    val releases = runCatching { api.wishlistReleases(0) }.getOrDefault(emptyList())
    val alerts = runCatching { api.alerts() }.getOrDefault(emptyList())
    api.close()
    notifyAlerts(alerts)
    notifyReleases(releases.filter { (it.daysLeft ?: 1) <= 0 })
    TodayWidget.refresh(applicationContext)
    val lows = games.filter { it.deal?.atLow == true && it.deal?.price != null }
    val store = applicationContext.getSharedPreferences("avisos", Context.MODE_PRIVATE)
    val before = store.getStringSet(KEY, emptySet()).orEmpty()
    val now = lows.map { "${it.id}:${it.deal!!.price}" }.toSet()
    val fresh = lows.filter { "${it.id}:${it.deal!!.price}" !in before }
    store.edit().putStringSet(KEY, now).apply()
    // La primera vez solo se toma nota, para no soltar de golpe todo lo que ya estaba en mínimo.
    if (!store.getBoolean(KEY_READY, false)) {
      store.edit().putBoolean(KEY_READY, true).apply()
      return Result.success()
    }
    fresh.forEach { notify(applicationContext, it.id, "Mínimo histórico: ${it.name}", it.deal!!.let { d -> "${fmtMoney(d.price, d.currency)} en ${d.shop ?: "oferta"}" + (d.cut?.let { c -> " (−$c %)" } ?: "") }) }
    return Result.success()
  }

  /** Avisa una vez de cada fallo (p. ej. el NPSSO de PlayStation caducado), hasta que se arregle y vuelva a fallar. */
  private fun notifyAlerts(alerts: List<dev.backloginfinito.app.data.AlertOut>) {
    val store = applicationContext.getSharedPreferences("avisos", Context.MODE_PRIVATE)
    val seen = store.getStringSet(KEY_ALERTS, emptySet()).orEmpty()
    val now = alerts.map { "${it.key}:${it.since}" }.toSet()
    store.edit().putStringSet(KEY_ALERTS, now).apply()
    alerts.filter { "${it.key}:${it.since}" !in seen }.forEach {
      notify(applicationContext, -1000 - it.key.hashCode() % 1000, it.title, it.text, CHANNEL_ALERTS, "Avisos del servidor")
    }
  }

  /** Avisa una vez de cada juego de la wishlist que sale hoy (o salió ayer). */
  private fun notifyReleases(out: List<dev.backloginfinito.app.data.GameCard>) {
    val store = applicationContext.getSharedPreferences("avisos", Context.MODE_PRIVATE)
    val seen = store.getStringSet(KEY_RELEASES, emptySet()).orEmpty()
    val fresh = out.filter { "${it.id}" !in seen }
    if (fresh.isEmpty()) return
    store.edit().putStringSet(KEY_RELEASES, seen + fresh.map { "${it.id}" }).apply()
    fresh.forEach {
      notify(applicationContext, it.id, "Ya ha salido: ${it.name}", "Está en tu wishlist", CHANNEL_RELEASES, "Lanzamientos de la wishlist")
    }
  }

  companion object {
    private const val KEY_RELEASES = "lanzamientos"
    private const val KEY_ALERTS = "avisos_servidor"
    private const val CHANNEL_ALERTS = "avisos"
    private const val CHANNEL_RELEASES = "lanzamientos"
    private const val KEY = "minimos"
    private const val KEY_READY = "minimos_listo"
    private const val CHANNEL = "minimos"

    fun schedule(context: Context) {
      val request =
        PeriodicWorkRequestBuilder<DealsWorker>(6, TimeUnit.HOURS)
          .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
          .build()
      WorkManager.getInstance(context).enqueueUniquePeriodicWork("minimos", ExistingPeriodicWorkPolicy.KEEP, request)
    }

    private fun notify(
      context: Context,
      gameId: Int,
      title: String,
      text: String,
      channel: String = CHANNEL,
      channelName: String = "Mínimos históricos",
    ) {
      if (Build.VERSION.SDK_INT >= 33 &&
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
      ) return
      val manager = context.getSystemService(NotificationManager::class.java)
      if (manager.getNotificationChannel(channel) == null) {
        manager.createNotificationChannel(NotificationChannel(channel, channelName, NotificationManager.IMPORTANCE_DEFAULT))
      }
      val open =
        PendingIntent.getActivity(
          context,
          gameId,
          Intent(context, MainActivity::class.java)
            .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra(MainActivity.EXTRA_GAME, gameId),
          PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
      val notification =
        NotificationCompat.Builder(context, channel)
          .setSmallIcon(R.drawable.ic_notification)
          .setContentTitle(title)
          .setContentText(text)
          .setStyle(NotificationCompat.BigTextStyle().bigText(text))
          .setContentIntent(open)
          .setAutoCancel(true)
          .build()
      NotificationManagerCompat.from(context).notify(channel, gameId, notification)
    }
  }
}
