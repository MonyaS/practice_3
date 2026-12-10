from __future__ import annotations

from helpers import make_assistant


def test_limits_default_to_null(client, auth):
    assistant_id = make_assistant(client, auth)
    body = client.get(f"/assistants/{assistant_id}", headers=auth).json()
    assert body["rate_limit_per_min"] is None
    assert body["daily_budget_usd"] is None


def test_limits_round_trip_and_validation(client, auth):
    assistant_id = make_assistant(client, auth)
    url = f"/assistants/{assistant_id}"
    ok = client.post(
        url, headers=auth, json={"rate_limit_per_min": 5, "daily_budget_usd": 1.5}
    )
    assert ok.status_code == 200
    assert (ok.json()["rate_limit_per_min"], ok.json()["daily_budget_usd"]) == (5, 1.5)
    # a partial modify leaves the limits untouched
    kept = client.post(url, headers=auth, json={"name": "renamed"}).json()
    assert kept["rate_limit_per_min"] == 5
    assert (
        client.post(url, headers=auth, json={"rate_limit_per_min": 0}).status_code
        == 422
    )
    assert (
        client.post(url, headers=auth, json={"daily_budget_usd": -1}).status_code == 422
    )
