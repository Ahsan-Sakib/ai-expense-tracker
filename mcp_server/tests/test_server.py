"""The MCP server tested through a real MCP client (in-process connection)."""

import json

import pytest
from conftest import expense_data
from mcp import Client

from expense_mcp.server import create_server

TOOLS = {
    "add_expense",
    "list_expenses",
    "get_expense",
    "update_expense",
    "delete_expense",
    "search_expenses",
    "get_total_expense",
    "get_category_summary",
    "get_monthly_summary",
    "get_recent_expenses",
    "get_spending_trend",
}
RESOURCES = {
    "expense://all",
    "expense://recent",
    "expense://summary/monthly",
    "expense://summary/weekly",
    "expense://categories",
    "expense://statistics",
}
TEMPLATES = {"expense://summary/monthly/{year}/{month}", "expense://expenses/{expense_id}"}
PROMPTS = {
    "expense_analysis",
    "monthly_report",
    "budget_advisor",
    "unusual_expense_detection",
    "spending_summary",
}


def connect(repo) -> Client:
    return Client(create_server(repo))


@pytest.fixture
def seeded(repo, clock):
    rows = [
        ("2026-11-10", 1500, "Bills", "Electricity bill"),
        ("2026-11-20", 300, "Food", "Rice and lentils"),
        ("2026-12-01", 200, "Food", "Coffee at office"),
        ("2026-12-03", 120, "Transport", "Rickshaw"),
        ("2026-12-07", 250, "Food", "Coffee with friends"),
        ("2026-12-08", 500, "Food", "Lunch"),
    ]
    for date, amount, category, description in rows:
        repo.add(expense_data(date=date, amount=amount, category=category, description=description))
        clock.advance(minutes=1)
    return repo


async def call(client, name, args=None) -> dict:
    result = await client.call_tool(name, args or {})
    assert not result.is_error, result.content
    return result.structured_content


async def call_error(client, name, args) -> dict:
    result = await client.call_tool(name, args)
    assert result.is_error
    return json.loads(result.content[0].text.split(": ", 1)[1])


async def read(client, uri) -> dict:
    result = await client.read_resource(uri)
    return json.loads(result.contents[0].text)


async def prompt(client, name, args=None) -> str:
    result = await client.get_prompt(name, args or {})
    return result.messages[0].content.text


# --------------------------------------------------------------------------- discovery


async def test_tool_discovery(repo):
    async with connect(repo) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert set(tools) == TOOLS
        assert all(t.description for t in tools.values())
        assert set(tools["add_expense"].input_schema["required"]) == {
            "date",
            "amount",
            "category",
            "description",
        }
        assert tools["delete_expense"].annotations.destructive_hint is True
        assert tools["list_expenses"].annotations.read_only_hint is True


async def test_resource_and_prompt_discovery(repo):
    async with connect(repo) as client:
        assert {str(r.uri) for r in (await client.list_resources()).resources} == RESOURCES
        templates = (await client.list_resource_templates()).resource_templates
        assert {t.uri_template for t in templates} == TEMPLATES
        prompts = {p.name: p for p in (await client.list_prompts()).prompts}
        assert set(prompts) == PROMPTS
        assert [(a.name, a.required) for a in prompts["monthly_report"].arguments] == [
            ("year", True),
            ("month", True),
        ]


# --------------------------------------------------------------------------- tools


async def test_add_expense(repo):
    async with connect(repo) as client:
        out = await call(
            client,
            "add_expense",
            {"date": "2026-12-08", "amount": 500, "category": "food", "description": "Lunch"},
        )
        assert out["expense"]["expense_id"] == "EXP-001"
        assert out["expense"]["category"] == "Food"
        assert out["expense"]["payment_method"] == "Cash"
        assert repo.get("EXP-001").description == "Lunch"


async def test_add_expense_validation_error_is_structured(repo):
    async with connect(repo) as client:
        err = await call_error(
            client,
            "add_expense",
            {"date": "2026-12-08", "amount": -5, "category": "Food", "description": "x"},
        )
        assert err["code"] == "invalid_argument"
        assert err["details"][0]["field"] == "amount"
        assert repo.all_expenses() == []


async def test_list_get_and_search(seeded):
    async with connect(seeded) as client:
        out = await call(client, "list_expenses", {"category": "Food", "start_date": "2026-12-01"})
        assert [e["description"] for e in out["expenses"]] == [
            "Lunch",
            "Coffee with friends",
            "Coffee at office",
        ]
        assert (await call(client, "get_expense", {"expense_id": "EXP-004"}))["expense"][
            "description"
        ] == "Rickshaw"
        assert (await call_error(client, "get_expense", {"expense_id": "EXP-099"}))["code"] == (
            "not_found"
        )
        found = await call(client, "search_expenses", {"query": "coffee"})
        assert found["count"] == 2


async def test_update_changes_only_given_fields(seeded):
    async with connect(seeded) as client:
        out = await call(client, "update_expense", {"expense_id": "EXP-006", "amount": 600})
        assert out["previous"]["amount"] == 500
        assert out["expense"]["amount"] == 600
        assert out["expense"]["description"] == "Lunch"
        assert seeded.get("EXP-006").amount == 600


async def test_update_without_changes_is_rejected(seeded):
    async with connect(seeded) as client:
        err = await call_error(client, "update_expense", {"expense_id": "EXP-006"})
        assert err["code"] == "invalid_argument"


async def test_delete_requires_confirmation(seeded):
    async with connect(seeded) as client:
        err = await call_error(client, "delete_expense", {"expense_id": "EXP-006"})
        assert err["code"] == "confirmation_required"
        assert seeded.get("EXP-006")

        out = await call(client, "delete_expense", {"expense_id": "EXP-006", "confirm": True})
        assert out["deleted"]["description"] == "Lunch"
        assert len(seeded.all_expenses()) == 5


async def test_totals_and_summaries(seeded):
    async with connect(seeded) as client:
        assert (await call(client, "get_total_expense"))["total"] == 2870
        food_dec = await call(
            client,
            "get_total_expense",
            {"start_date": "2026-12-01", "end_date": "2026-12-31", "category": "Food"},
        )
        assert (food_dec["total"], food_dec["count"]) == (950, 3)

        cats = await call(client, "get_category_summary", {"start_date": "2026-12-01"})
        assert [(c["category"], c["total"]) for c in cats["categories"]] == [
            ("Food", 950),
            ("Transport", 120),
        ]

        month = await call(client, "get_monthly_summary", {"year": 2026, "month": 12})
        assert (month["total"], month["count"], month["average"]) == (1070, 4, 267.5)
        assert month["highest"]["description"] == "Lunch"
        assert month["categories"][0] == {
            "category": "Food",
            "total": 950,
            "count": 3,
            "percentage": 88.8,
        }

        assert month["daily"] == [
            {"date": "2026-12-01", "total": 200},
            {"date": "2026-12-03", "total": 120},
            {"date": "2026-12-07", "total": 250},
            {"date": "2026-12-08", "total": 500},
        ]

        err = await call_error(client, "get_monthly_summary", {"year": 2026, "month": 13})
        assert err["code"] == "invalid_argument"


async def test_spending_trend(seeded):
    async with connect(seeded) as client:
        trend = await call(client, "get_spending_trend", {"months": 3})
        assert trend == {
            "currency": "BDT",
            "months": [
                {"month": "2026-10", "total": 0, "count": 0},
                {"month": "2026-11", "total": 1800, "count": 2},
                {"month": "2026-12", "total": 1070, "count": 4},
            ],
        }
        assert len((await call(client, "get_spending_trend"))["months"]) == 6
        result = await client.call_tool("get_spending_trend", {"months": 25})
        assert result.is_error


async def test_recent_expenses(seeded):
    async with connect(seeded) as client:
        out = await call(client, "get_recent_expenses", {"limit": 2})
        assert [e["description"] for e in out["expenses"]] == ["Lunch", "Coffee with friends"]


async def test_tools_on_empty_spreadsheet(repo):
    async with connect(repo) as client:
        assert (await call(client, "get_recent_expenses"))["expenses"] == []
        assert (await call(client, "get_total_expense"))["total"] == 0
        month = await call(client, "get_monthly_summary", {"year": 2026, "month": 12})
        assert (month["count"], month["highest"]) == (0, None)


# --------------------------------------------------------------------------- resources


async def test_resources(seeded):
    async with connect(seeded) as client:
        assert (await read(client, "expense://all"))["count"] == 6
        assert (await read(client, "expense://recent"))["expenses"][0]["description"] == "Lunch"
        assert (await read(client, "expense://summary/monthly"))["total"] == 1070
        assert (await read(client, "expense://summary/monthly/2026/11"))["total"] == 1800

        weekly = await read(client, "expense://summary/weekly")
        assert (weekly["start_date"], weekly["end_date"], weekly["total"]) == (
            "2026-12-02",
            "2026-12-08",
            870,
        )
        assert len(weekly["days"]) == 3

        cats = await read(client, "expense://categories")
        assert "Entertainment" in cats["categories"]
        assert cats["payment_methods"] == ["Cash", "Card", "Mobile Banking", "Other"]

        stats = await read(client, "expense://statistics")
        assert (stats["first_date"], stats["last_date"], stats["malformed_rows"]) == (
            "2026-11-10",
            "2026-12-08",
            0,
        )
        assert stats["lowest"]["description"] == "Rickshaw"

        assert (await read(client, "expense://expenses/EXP-002"))[
            "description"
        ] == "Rice and lentils"


async def test_resources_on_empty_spreadsheet(repo):
    async with connect(repo) as client:
        for uri in RESOURCES:
            await read(client, uri)
        assert (await read(client, "expense://statistics"))["count"] == 0


# --------------------------------------------------------------------------- prompts


async def test_prompts_use_real_data(seeded):
    async with connect(seeded) as client:
        report = await prompt(client, "monthly_report", {"year": "2026", "month": "12"})
        assert "December 2026" in report
        assert "Coffee with friends" in report
        assert "never invent" in report

        analysis = await prompt(client, "expense_analysis", {"start_date": "2026-11-01"})
        assert "Electricity bill" in analysis

        advice = await prompt(client, "budget_advisor", {"monthly_budget": "5000"})
        data = json.loads(advice.split("```json\n", 1)[1].rsplit("```", 1)[0])
        assert [m["start_date"] for m in data["months"]] == [
            "2026-09-01",
            "2026-10-01",
            "2026-11-01",
            "2026-12-01",
        ]
        assert data["monthly_budget"] == 5000

        unusual = await prompt(client, "unusual_expense_detection")
        assert "flagged_by_rule" in unusual

        summary = await prompt(
            client, "spending_summary", {"start_date": "2026-12-01", "end_date": "2026-12-08"}
        )
        assert '"total": 1070' in summary


async def test_prompt_with_no_data(repo):
    async with connect(repo) as client:
        text = await prompt(client, "monthly_report", {"year": "2026", "month": "12"})
        assert '"transactions_total": 0' in text
        assert "If there are no expenses" in text
