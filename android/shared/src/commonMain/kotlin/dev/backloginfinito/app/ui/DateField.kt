package dev.backloginfinito.app.ui

import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp

private const val DAY_MS = 86_400_000L

/**
 * Una fecha ("2026-12-28"): al tocarla se abre un calendario, sin días futuros.
 * Con [partial] el lápiz deja escribirla, para poner solo el año o el mes de algo antiguo.
 */
@Composable
fun DateField(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier = Modifier, partial: Boolean = false) {
  var open by remember { mutableStateOf(false) }
  var typing by remember { mutableStateOf(false) }
  var text by remember { mutableStateOf(TextFieldValue()) }
  val focus = remember { FocusRequester() }
  val touches = remember { MutableInteractionSource() }
  LaunchedEffect(typing) {
    if (typing) focus.requestFocus()
    else touches.interactions.collect { if (it is PressInteraction.Release) open = true }
  }
  OutlinedTextField(
    value = if (typing) text else TextFieldValue(if (epochDay(value) == null) value else fmtDate(value)),
    onValueChange = {
      if (typing) {
        text = it
        onChange(it.text)
      }
    },
    readOnly = !typing,
    label = { Text(label) },
    placeholder = if (typing) ({ Text("2024, 2024-05 o 2024-05-12") }) else null,
    supportingText =
      if (partial) ({ Text(if (typing) "Año, año-mes o fecha: 2024, 2024-05 o 2024-05-12" else "Con el lápiz puedes poner solo el año o el mes") })
      else null,
    trailingIcon = {
      if (partial && !typing) {
        IconButton(
          onClick = {
            text = TextFieldValue(value, TextRange(0, value.length)) // todo marcado: lo que escribas lo sustituye
            typing = true
          }
        ) { Icon(Icons.Outlined.Edit, "Escribir la fecha", tint = Palette.textMuted) }
      } else {
        IconButton(onClick = { open = true }) { Icon(Icons.Outlined.CalendarMonth, "Abrir el calendario", tint = Palette.textMuted) }
      }
    },
    isError = value.isNotBlank() && normalizeFinishDate(value) == null,
    singleLine = true,
    interactionSource = touches,
    modifier = modifier.focusRequester(focus),
  )
  if (open) {
    CalendarDialog(normalizeFinishDate(value), onDismiss = { open = false }) {
      onChange(it)
      typing = false
      open = false
    }
  }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CalendarDialog(initial: String?, onDismiss: () -> Unit, onPick: (String) -> Unit) {
  val today = todayIso()
  val lastDay = epochDay(today) ?: 0L
  // "2026" a secas se lee como 31 dic: si eso aún no ha llegado, el calendario se abre en hoy
  val start = (epochDay(initial) ?: lastDay).coerceAtMost(lastDay)
  val lastYear = today.take(4).toInt()
  val state =
    rememberDatePickerState(
      initialSelectedDateMillis = start * DAY_MS,
      yearRange = 1970..lastYear,
      selectableDates =
        remember(lastDay) {
          object : SelectableDates {
            override fun isSelectableDate(utcTimeMillis: Long) = utcTimeMillis <= lastDay * DAY_MS

            override fun isSelectableYear(year: Int) = year <= lastYear
          }
        },
    )
  val picked = state.selectedDateMillis?.let { isoFromEpochDay(it.floorDiv(DAY_MS)) }
  DatePickerDialog(
    onDismissRequest = onDismiss,
    confirmButton = { TextButton(enabled = picked != null, onClick = { picked?.let(onPick) }) { Text("Aceptar") } },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  ) {
    DatePicker(
      state = state,
      modifier = Modifier.verticalScroll(rememberScrollState()),
      title = null,
      headline = {
        Text(fmtDate(picked), style = MaterialTheme.typography.headlineSmall, modifier = Modifier.padding(start = 24.dp, top = 20.dp, bottom = 12.dp))
      },
      showModeToggle = false,
    )
  }
}
