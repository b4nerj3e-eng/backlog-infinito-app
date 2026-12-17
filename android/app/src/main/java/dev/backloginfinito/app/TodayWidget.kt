package dev.backloginfinito.app

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.view.View
import android.widget.RemoteViews
import dev.backloginfinito.app.data.Api
import dev.backloginfinito.app.data.Prefs
import dev.backloginfinito.app.data.TodayRow
import dev.backloginfinito.app.platform.AndroidPlatform
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Widget «Hoy»: lo que toca jugar hoy y el check de hecho, sin abrir la app. */
class TodayWidget : AppWidgetProvider() {
  override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
    load(context, goAsync())
  }

  override fun onReceive(context: Context, intent: Intent) {
    when (intent.action) {
      ACTION_TOGGLE -> {
        val key = intent.getStringExtra(EXTRA_KEY) ?: return
        val done = intent.getBooleanExtra(EXTRA_DONE, true)
        load(context, goAsync()) { api -> api.markToday(key, done).today }
      }
      ACTION_REFRESH -> load(context, goAsync())
      else -> super.onReceive(context, intent)
    }
  }

  companion object {
    private const val ACTION_TOGGLE = "dev.backloginfinito.app.HOY_CHECK"
    private const val ACTION_REFRESH = "dev.backloginfinito.app.HOY_REFRESCAR"
    private const val EXTRA_KEY = "clave"
    private const val EXTRA_DONE = "hecho"
    private const val ROWS = 6
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val rowIds = intArrayOf(R.id.row0, R.id.row1, R.id.row2, R.id.row3, R.id.row4, R.id.row5)
    private val openIds = intArrayOf(R.id.open0, R.id.open1, R.id.open2, R.id.open3, R.id.open4, R.id.open5)
    private val gameIds = intArrayOf(R.id.game0, R.id.game1, R.id.game2, R.id.game3, R.id.game4, R.id.game5)
    private val goalIds = intArrayOf(R.id.goal0, R.id.goal1, R.id.goal2, R.id.goal3, R.id.goal4, R.id.goal5)
    private val checkIds = intArrayOf(R.id.check0, R.id.check1, R.id.check2, R.id.check3, R.id.check4, R.id.check5)

    /** Pide que se repinten todos los widgets (al cambiar algo en la app). */
    fun refresh(context: Context) {
      context.sendBroadcast(Intent(context, TodayWidget::class.java).setAction(ACTION_REFRESH))
    }

    private fun load(
      context: Context,
      pending: PendingResult,
      fetch: suspend (Api) -> List<TodayRow> = { it.today().today },
    ) {
      AndroidPlatform.context = context.applicationContext
      scope.launch {
        try {
          val prefs = Prefs()
          val views =
            if (!prefs.configured) {
              render(context, null, "Abre la app y conecta el servidor.")
            } else {
              val api = Api(prefs.serverUrl, prefs.token)
              try {
                render(context, fetch(api), null)
              } catch (e: Exception) {
                render(context, null, "Sin conexión con el servidor. Toca ↻ para reintentar.")
              } finally {
                api.close()
              }
            }
          val manager = AppWidgetManager.getInstance(context)
          manager.updateAppWidget(ComponentName(context, TodayWidget::class.java), views)
        } finally {
          pending.finish()
        }
      }
    }

    private fun render(context: Context, rows: List<TodayRow>?, message: String?): RemoteViews {
      val v = RemoteViews(context.packageName, R.layout.widget_hoy)
      v.setOnClickPendingIntent(
        R.id.refresh,
        PendingIntent.getBroadcast(
          context,
          900,
          Intent(context, TodayWidget::class.java).setAction(ACTION_REFRESH),
          PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        ),
      )
      v.setOnClickPendingIntent(R.id.title, openApp(context, 0, 901))
      val list = rows.orEmpty()
      if (rows != null) {
        val done = list.count { it.done }
        v.setTextViewText(R.id.title, if (list.isEmpty()) "Hoy" else "Hoy · $done de ${list.size}")
      }
      val empty = message ?: if (list.isEmpty()) "Nada para hoy. Marca «Jugando ahora» en Carriles." else null
      v.setViewVisibility(R.id.empty, if (empty != null) View.VISIBLE else View.GONE)
      empty?.let { v.setTextViewText(R.id.empty, it) }
      for (i in 0 until ROWS) {
        val r = list.getOrNull(i)
        if (r == null) {
          v.setViewVisibility(rowIds[i], View.GONE)
          continue
        }
        v.setViewVisibility(rowIds[i], View.VISIBLE)
        v.setTextViewText(gameIds[i], r.game + (r.badge?.let { " · $it" } ?: ""))
        v.setTextViewText(goalIds[i], r.goal)
        v.setTextColor(goalIds[i], if (r.done) 0xFF5C6370.toInt() else 0xFF9AA3B2.toInt())
        v.setTextViewText(checkIds[i], if (r.done) "✓" else "○")
        v.setTextColor(checkIds[i], if (r.done) 0xFF5BD08A.toInt() else 0xFF7C9CFF.toInt())
        v.setOnClickPendingIntent(
          checkIds[i],
          PendingIntent.getBroadcast(
            context,
            i,
            Intent(context, TodayWidget::class.java)
              .setAction(ACTION_TOGGLE)
              .putExtra(EXTRA_KEY, r.key)
              .putExtra(EXTRA_DONE, !r.done),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
          ),
        )
        v.setOnClickPendingIntent(openIds[i], openApp(context, r.gameId ?: 0, 100 + i))
      }
      return v
    }

    private fun openApp(context: Context, gameId: Int, code: Int): PendingIntent =
      PendingIntent.getActivity(
        context,
        code,
        Intent(context, MainActivity::class.java)
          .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
          .apply { if (gameId > 0) putExtra(MainActivity.EXTRA_GAME, gameId) },
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
      )
  }
}
