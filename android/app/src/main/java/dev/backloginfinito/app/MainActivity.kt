package dev.backloginfinito.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import dev.backloginfinito.app.platform.AndroidPlatform
import dev.backloginfinito.app.platform.SharedSearch
import dev.backloginfinito.app.ui.BacklogApp

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    AndroidPlatform.context = applicationContext
    enableEdgeToEdge()
    if (savedInstanceState == null) handle(intent)
    DealsWorker.schedule(applicationContext)
    if (Build.VERSION.SDK_INT >= 33 &&
      checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
    ) {
      requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
    }
    setContent { BacklogApp() }
  }

  override fun onStop() {
    super.onStop()
    // Lo que hayas marcado en la app se ve también en el widget
    TodayWidget.refresh(applicationContext)
  }

  override fun onNewIntent(intent: Intent) {
    super.onNewIntent(intent)
    handle(intent)
  }

  private fun handle(intent: Intent?) {
    intent?.getIntExtra(EXTRA_GAME, 0)?.takeIf { it > 0 }?.let {
      SharedSearch.openGame = it
      return
    }
    if (intent?.action != Intent.ACTION_SEND) return
    val text = intent.getStringExtra(Intent.EXTRA_TEXT) ?: return
    val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT)
    SharedSearch.text = shareToQuery(text, subject)
  }

  companion object {
    const val EXTRA_GAME = "abrir_juego"
  }
}

private val urlRegex = Regex("""https?://\S+""")
private val steamRegex = Regex("""store\.steampowered\.com/app/\d+/([^/?#\s]+)""")
private val igdbRegex = Regex("""igdb\.com/games/([a-z0-9-]+)""")
private val gogRegex = Regex("""gog\.com/(?:[a-z]{2}/)?game/([a-z0-9_]+)""")

/** Saca un nombre de juego de lo compartido: enlaces de Steam, IGDB o GOG, o el título que acompaña al enlace. */
fun shareToQuery(text: String, subject: String? = null): String? {
  steamRegex.find(text)?.let { return it.groupValues[1].replace('_', ' ').trim() }
  igdbRegex.find(text)?.let { return it.groupValues[1].replace('-', ' ').trim() }
  gogRegex.find(text)?.let { return it.groupValues[1].replace('_', ' ').trim() }
  val clean = listOfNotNull(text.replace(urlRegex, ""), subject).map { cleanTitle(it) }.firstOrNull { it.length >= 2 }
  return clean
}

private fun cleanTitle(raw: String): String =
  raw.replace(Regex("""\s*[|\-–—]\s*(HowLongToBeat|HLTB|IGDB(\.com)?|Steam|GOG\.com|Metacritic).*$""", RegexOption.IGNORE_CASE), "")
    .replace(Regex("""^(Save \d+% on|Ahorra un \d+% en)\s+""", RegexOption.IGNORE_CASE), "")
    .replace(Regex("""\s+on Steam$""", RegexOption.IGNORE_CASE), "")
    .replace(Regex("""^How long is\s+""", RegexOption.IGNORE_CASE), "")
    .replace(Regex("""\?$"""), "")
    .trim()
    .trim('"', '“', '”')
