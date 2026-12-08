package com.ahsanlab.expensetracker.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.automirrored.filled.ReceiptLong
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.PieChart
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.ahsanlab.expensetracker.ui.chat.ChatScreen
import com.ahsanlab.expensetracker.ui.detail.ExpenseDetailScreen
import com.ahsanlab.expensetracker.ui.history.HistoryScreen
import com.ahsanlab.expensetracker.ui.settings.SettingsScreen
import com.ahsanlab.expensetracker.ui.summary.CategoryBreakdownScreen
import com.ahsanlab.expensetracker.ui.summary.MonthlySummaryScreen
import kotlinx.serialization.Serializable
import kotlin.reflect.KClass

@Serializable object ChatRoute
@Serializable object HistoryRoute
@Serializable object SummaryRoute
@Serializable object CategoriesRoute
@Serializable object SettingsRoute
@Serializable data class DetailRoute(val id: String)

private data class Tab(val route: Any, val routeClass: KClass<*>, val label: String, val icon: ImageVector)

private val TABS = listOf(
    Tab(ChatRoute, ChatRoute::class, "Chat", Icons.AutoMirrored.Filled.Chat),
    Tab(HistoryRoute, HistoryRoute::class, "History", Icons.AutoMirrored.Filled.ReceiptLong),
    Tab(SummaryRoute, SummaryRoute::class, "Summary", Icons.Filled.CalendarMonth),
    Tab(CategoriesRoute, CategoriesRoute::class, "Categories", Icons.Filled.PieChart),
    Tab(SettingsRoute, SettingsRoute::class, "Settings", Icons.Filled.Settings),
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppNavigation() {
    val navController = rememberNavController()
    val entry by navController.currentBackStackEntryAsState()
    val destination = entry?.destination
    val currentTab = TABS.find { tab -> destination?.hasRoute(tab.routeClass) == true }
    val openExpense: (String) -> Unit = { id -> navController.navigate(DetailRoute(id)) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(currentTab?.label ?: "Expense") },
                navigationIcon = {
                    if (currentTab == null) {
                        IconButton(onClick = { navController.popBackStack() }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                        }
                    }
                },
            )
        },
        bottomBar = {
            NavigationBar {
                TABS.forEach { tab ->
                    NavigationBarItem(
                        selected = tab == currentTab,
                        onClick = {
                            navController.navigate(tab.route) {
                                popUpTo(navController.graph.findStartDestination().id) { saveState = true }
                                launchSingleTop = true
                                restoreState = true
                            }
                        },
                        icon = { Icon(tab.icon, contentDescription = null) },
                        label = { Text(tab.label) },
                    )
                }
            }
        },
    ) { padding ->
        NavHost(navController, startDestination = ChatRoute, modifier = Modifier.padding(padding)) {
            composable<ChatRoute> { ChatScreen(onExpenseClick = openExpense) }
            composable<HistoryRoute> { HistoryScreen(onExpenseClick = openExpense) }
            composable<SummaryRoute> { MonthlySummaryScreen(onExpenseClick = openExpense) }
            composable<CategoriesRoute> { CategoryBreakdownScreen() }
            composable<SettingsRoute> { SettingsScreen() }
            composable<DetailRoute> { ExpenseDetailScreen() }
        }
    }
}
