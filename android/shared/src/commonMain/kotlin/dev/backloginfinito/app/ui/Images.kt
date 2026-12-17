package dev.backloginfinito.app.ui

import androidx.compose.runtime.Composable
import coil3.ImageLoader
import coil3.Uri
import coil3.compose.setSingletonImageLoaderFactory
import coil3.map.Mapper
import coil3.network.ktor3.KtorNetworkFetcherFactory
import coil3.request.Options
import coil3.request.crossfade
import coil3.toUri
import dev.backloginfinito.app.platform.isWeb
import io.ktor.http.encodeURLParameter

/**
 * En la web, el navegador no deja cargar imágenes de IGDB o SteamGridDB desde otra web,
 * así que se piden a través del servidor (/img?u=...).
 */
object ImageProxy {
  var base: String = ""
}

private class ProxyMapper : Mapper<String, Uri> {
  override fun map(data: String, options: Options): Uri? {
    val base = ImageProxy.base
    if (base.isBlank() || !data.startsWith("http") || data.startsWith(base)) return null
    return "$base/img?u=${data.encodeURLParameter()}".toUri()
  }
}

@Composable
fun ConfigureImages() {
  setSingletonImageLoaderFactory { context ->
    ImageLoader.Builder(context)
      .components {
        if (isWeb) add(ProxyMapper())
        add(KtorNetworkFetcherFactory())
      }
      .crossfade(true)
      .build()
  }
}
