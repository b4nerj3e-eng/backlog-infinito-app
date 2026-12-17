package dev.backloginfinito.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.StarHalf
import androidx.compose.material.icons.outlined.Star
import androidx.compose.material.icons.outlined.StarOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val starColor = Color(0xFFF5C451)

/** Estrellas con medias: [value] va de 1 a 10 (10 = cinco estrellas). Tocar la mitad izquierda pone media. */
@Composable
fun StarRating(value: Int?, onChange: ((Int?) -> Unit)? = null, size: Dp = 32.dp) {
  Row(verticalAlignment = Alignment.CenterVertically) {
    for (star in 1..5) {
      val full = (value ?: 0) >= star * 2
      val half = !full && (value ?: 0) == star * 2 - 1
      Box(Modifier.size(size)) {
        Icon(
          when {
            full -> Icons.Outlined.Star
            half -> Icons.AutoMirrored.Outlined.StarHalf
            else -> Icons.Outlined.StarOutline
          },
          contentDescription = null,
          tint = if (full || half) starColor else Palette.textQuiet,
          modifier = Modifier.size(size),
        )
        if (onChange != null) {
          Row(Modifier.matchParentSize()) {
            Box(Modifier.weight(1f).fillMaxHeight().clickable { onChange(star * 2 - 1) })
            Box(
              Modifier.weight(1f).fillMaxHeight().clickable {
                onChange(if (value == star * 2) null else star * 2)
              }
            )
          }
        }
      }
    }
  }
}

/** Texto corto de la nota, p. ej. "4,5 ★". */
fun ratingLabel(value: Int?): String? = value?.let { (if (it % 2 == 0) "${it / 2}" else "${it / 2},5") + " ★" }

/**
 * Al terminar un juego: cómo lo has acabado (historia o 100 %), horas totales, nota y comentario.
 * Las horas vienen rellenas con lo que ya llevas; si las cambias se guardan como manuales.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun FinishDialog(
  name: String,
  hours: Double?,
  synced: String? = null,
  onDismiss: () -> Unit,
  onConfirm: (status: String, rating: Int?, review: String?, hours: Double?, finishedOn: String?) -> Unit,
) {
  val initialHours = hours?.takeIf { it > 0 }?.let { if (it % 1.0 == 0.0) it.toLong().toString() else it.toString() }.orEmpty()
  var status by remember { mutableStateOf("terminado") }
  var hoursText by remember { mutableStateOf(initialHours) }
  var rating by remember { mutableStateOf<Int?>(null) }
  var review by remember { mutableStateOf("") }
  var finishedOn by remember { mutableStateOf(todayIso()) }
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text(name) },
    text = {
      Column(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.verticalScroll(rememberScrollState())) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          listOf("terminado" to "Terminado", "completado" to "Completado 100 %", "abandonado" to "Abandonado").forEach { (key, label) ->
            FilterChip(selected = status == key, onClick = { status = key }, label = { Text(label) })
          }
        }
        OutlinedTextField(
          value = finishedOn,
          onValueChange = { finishedOn = it },
          label = { Text(if (status == "abandonado") "Fecha" else "Terminado el") },
          supportingText = { Text("Año, año-mes o fecha: 2024, 2024-05 o 2024-05-12") },
          isError = normalizeFinishDate(finishedOn) == null,
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
          value = hoursText,
          onValueChange = { hoursText = it },
          label = { Text(if (status == "completado") "Horas totales hasta el 100 %" else "Horas totales") },
          supportingText = synced?.let { { Text("Sincronizadas con $it. Si las cambias, pasan a manuales.") } },
          singleLine = true,
          keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
          modifier = Modifier.fillMaxWidth(),
        )
        Text("¿Qué te ha parecido? Toca la mitad de una estrella para media.", color = Palette.textMuted, fontSize = 13.sp)
        StarRating(rating, onChange = { rating = it }, size = 38.dp)
        OutlinedTextField(
          value = review,
          onValueChange = { review = it },
          label = { Text("Comentario (opcional)") },
          minLines = 2,
          modifier = Modifier.fillMaxWidth(),
        )
      }
    },
    confirmButton = {
      TextButton(enabled = normalizeFinishDate(finishedOn) != null, onClick = {
        val h = hoursText.trim().replace(',', '.').toDoubleOrNull()?.takeIf { hoursText.trim() != initialHours }
        onConfirm(status, rating, review.trim().ifEmpty { null }, h, normalizeFinishDate(finishedOn))
      }) { Text("Guardar") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
}
