from portfolio_app.research_workspace import tearsheet_availability


def test_insufficient_archived_data_selects_prompt_branches():
    curve = [
        {"date": "2026-01-02", "daily_return": 0.01},
        {"date": "2026-02-02", "daily_return": -0.01},
    ]
    assert tearsheet_availability(curve) == {"monthly": False, "histogram": False}
