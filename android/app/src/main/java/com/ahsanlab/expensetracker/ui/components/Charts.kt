package com.ahsanlab.expensetracker.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

// Colors validated for colorblind safety and contrast (light / dark surface).
private val SERIES = Color(0xFF257DE0) to Color(0xFF338CED)
private val CATEGORY_COLORS = mapOf(
    "Food" to (Color(0xFF257DE0) to Color(0xFF338CED)),
    "Transport" to (Color(0xFFF47230) to Color(0xFFE76624)),
    "Shopping" to (Color(0xFF00B894) to Color(0xFF00A888)),
    "Bills" to (Color(0xFFF2A600) to Color(0xFFD28E05)),
    "Health" to (Color(0xFFEE7FAC) to Color(0xFFE24D8B)),
    "Entertainment" to (Color(0xFF008A17) to Color(0xFF0AAC23)),
    "Other" to (Color(0xFF6A4CE2) to Color(0xFF9887EF)),
)

@Composable
private fun pick(colors: Pair<Color, Color>): Color =
    if (MaterialTheme.colorScheme.surface.luminance() < 0.5f) colors.second else colors.first

/** Each category always has the same color, whatever its rank. */
@Composable
fun categoryColor(category: String): Color = pick(CATEGORY_COLORS[category] ?: CATEGORY_COLORS.getValue("Other"))

/**
 * Vertical bars for one series. Tap a bar to see its value in the caption above the chart.
 * [labels] has one entry per bar; use "" to leave a bar unlabeled.
 */
@Composable
fun BarChart(
    values: List<Double>,
    labels: List<String>,
    describe: (Int) -> String,
    contentDescription: String,
    modifier: Modifier = Modifier,
) {
    var selected by remember(values) { mutableStateOf<Int?>(null) }
    val max = values.maxOrNull()?.takeIf { it > 0 } ?: 1.0
    val color = pick(SERIES)

    Column(modifier.semantics { this.contentDescription = contentDescription }) {
        Text(
            selected?.let(describe) ?: "Tap a bar for details",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Row(
            modifier = Modifier.fillMaxWidth().height(120.dp),
            horizontalArrangement = Arrangement.spacedBy(2.dp),
            verticalAlignment = Alignment.Bottom,
        ) {
            values.forEachIndexed { i, value ->
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .clickable { selected = if (selected == i) null else i },
                    contentAlignment = Alignment.BottomCenter,
                ) {
                    if (value > 0) {
                        val dimmed = selected != null && selected != i
                        Box(
                            Modifier
                                .widthIn(max = 32.dp)
                                .fillMaxWidth()
                                .fillMaxHeight((value / max).toFloat().coerceAtLeast(0.02f))
                                .background(
                                    if (dimmed) color.copy(alpha = 0.4f) else color,
                                    RoundedCornerShape(topStart = 4.dp, topEnd = 4.dp),
                                ),
                        )
                    }
                }
            }
        }
        HorizontalDivider()
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
            labels.forEach { label ->
                Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
                    Text(
                        label,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        softWrap = false,
                        modifier = Modifier.wrapContentWidth(unbounded = true),
                    )
                }
            }
        }
    }
}

/** One whole split into parts, as a thin bar. The list next to it names the parts. */
@Composable
fun SegmentedBar(parts: List<Pair<Color, Double>>, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier.fillMaxWidth().height(12.dp),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        parts.filter { it.second > 0 }.forEach { (color, share) ->
            Box(
                Modifier
                    .weight(share.toFloat())
                    .fillMaxHeight()
                    .background(color, RoundedCornerShape(4.dp)),
            )
        }
    }
}

@Composable
fun Swatch(color: Color) {
    Box(Modifier.size(12.dp).background(color, RoundedCornerShape(3.dp)))
}
