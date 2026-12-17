package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowDropDown
import androidx.compose.material.icons.outlined.ArrowDropUp
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.clickable
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.PopupProperties
import kotlin.math.abs

/** Colores para etiquetas, plataformas y géneros: siempre el mismo para el mismo nombre. */
private val chipPalette =
  listOf(
    Color(0xFF8EA6FF),
    Color(0xFFF2A65A),
    Color(0xFF5CC8A8),
    Color(0xFFE98AB0),
    Color(0xFFB79CFF),
    Color(0xFFE3CF6A),
    Color(0xFF7FD3E8),
    Color(0xFFF28B82),
    Color(0xFF9BD67E),
    Color(0xFFD4A5FF),
    Color(0xFFFFB38A),
    Color(0xFF6FB7FF),
  )

fun chipColor(name: String): Color = chipPalette[abs(name.trim().lowercase().hashCode()) % chipPalette.size]

/** Píldora con el color propio de su nombre. */
@Composable
fun ColorPill(text: String, small: Boolean = false, onClick: (() -> Unit)? = null) {
  val c = chipColor(text)
  Text(
    text,
    color = c,
    fontSize = if (small) 11.sp else 12.sp,
    fontWeight = FontWeight.Medium,
    maxLines = 1,
    overflow = TextOverflow.Ellipsis,
    modifier =
      Modifier.clip(RoundedCornerShape(8.dp))
        .background(c.copy(alpha = 0.16f))
        .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
        .padding(horizontal = if (small) 7.dp else 10.dp, vertical = if (small) 3.dp else 5.dp),
  )
}

/**
 * Campo de texto con desplegable que filtra mientras escribes. Puedes elegir una opción o dejar
 * lo que hayas escrito si no está en la lista.
 */
@Composable
fun SearchableField(
  label: String,
  value: String,
  options: List<String>,
  onChange: (String) -> Unit,
  modifier: Modifier = Modifier,
) {
  var open by remember { mutableStateOf(false) }
  // Con el botón de la flecha se ven todas las opciones aunque lo escrito no coincida con ninguna
  var showAll by remember { mutableStateOf(false) }
  val query = value.trim().lowercase()
  val filtered =
    (if (query.isEmpty()) options else options.filter { it.lowercase().contains(query) })
      .filter { !it.equals(value.trim(), ignoreCase = true) }
  val matches = if (showAll) options else filtered.take(12)
  Box(modifier) {
    OutlinedTextField(
      value = value,
      onValueChange = {
        onChange(it)
        showAll = false
        open = true
      },
      label = { Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis) },
      singleLine = true,
      trailingIcon = {
        IconButton(onClick = {
          val closing = open && showAll
          showAll = !closing
          open = !closing
        }) {
          Icon(if (open && showAll) Icons.Outlined.ArrowDropUp else Icons.Outlined.ArrowDropDown, contentDescription = "Ver opciones")
        }
      },
      modifier = Modifier.onFocusChanged { if (it.isFocused) open = true },
    )
    DropdownMenu(
      expanded = open && matches.isNotEmpty(),
      onDismissRequest = {
        open = false
        showAll = false
      },
      properties = PopupProperties(focusable = false),
    ) {
      matches.forEach { option ->
        DropdownMenuItem(
          text = {
            Text(
              option,
              color = chipColor(option),
              fontWeight = if (option.equals(value.trim(), ignoreCase = true)) androidx.compose.ui.text.font.FontWeight.Bold else null,
            )
          },
          onClick = {
            onChange(option)
            open = false
            showAll = false
          },
        )
      }
    }
  }
}
