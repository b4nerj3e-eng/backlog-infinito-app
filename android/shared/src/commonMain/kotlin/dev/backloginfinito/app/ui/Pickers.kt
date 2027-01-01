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

/** Los subgéneros habituales llevan un color elegido a mano, para que no se confundan unos con otros. */
private val familyColors =
  mapOf(
    "jrpg" to Color(0xFFF57FB5),
    "acción / action rpg" to Color(0xFFF59A45),
    "mundo abierto / aaa" to Color(0xFFEBD957),
    "wrpg / crpg" to Color(0xFF78CF62),
    "srpg / táctico" to Color(0xFFB083FF),
    "dungeon crawler" to Color(0xFF35C7AE),
    "visual novel / narrativa" to Color(0xFF6C9BFF),
    "acción / aventura" to Color(0xFF62D2F7),
    "soulslike" to Color(0xFFF0604F),
    "estrategia / puzle" to Color(0xFFC2A07A),
    "puzle" to Color(0xFFC2A07A),
    "deckbuilder" to Color(0xFFDB66E0),
    "aventura / supervivencia" to Color(0xFFB8734A),
    "otros" to Color(0xFFB4BBC8),
  )

fun chipColor(name: String): Color {
  val key = name.trim().lowercase()
  // «Familia · variante» va con el color de su familia
  return familyColors[key.substringBefore(" · ")] ?: chipPalette[abs(key.hashCode()) % chipPalette.size]
}

/** Etiqueta en forma de píldora (plataforma, tienda, #etiqueta…). */
@Composable
fun ColorPill(text: String, small: Boolean = false, onClick: (() -> Unit)? = null) {
  Text(
    text,
    color = Palette.text,
    fontSize = if (small) 11.5.sp else 13.sp,
    fontWeight = FontWeight.Medium,
    maxLines = 1,
    overflow = TextOverflow.Ellipsis,
    modifier =
      Modifier.clip(RoundedCornerShape(50))
        .background(Palette.glass)
        .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
        .padding(horizontal = if (small) 9.dp else 13.dp, vertical = if (small) 3.dp else 6.dp),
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
