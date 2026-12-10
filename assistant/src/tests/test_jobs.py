from __future__ import annotations

import asyncio

from helpers import answer, broken, make_assistant, scripted

from apps.general.metrics import JOBS_IN_FLIGHT


def job_body(assistant_id):
    return {
        "assistant_id": assistant_id,
        "thread": {"messages": [{"role": "user", "content": "hi"}]},
    }


def test_202_then_done(client, auth, agent_env):
    agent_env.model = scripted(answer("готово"))
    assistant_id = make_assistant(client, auth)
    created = client.post("/jobs", headers=auth, json=job_body(assistant_id))
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    job = client.get(f"/jobs/{job_id}", headers=auth).json()
    assert job["status"] == "done"
    assert job["result"]["answer"] == "готово"
    assert job["result"]["run"]["status"] == "completed"
    assert JOBS_IN_FLIGHT._value.get() == 0


def test_failed_job(client, auth, agent_env):
    agent_env.model = broken()
    assistant_id = make_assistant(client, auth)
    job_id = client.post("/jobs", headers=auth, json=job_body(assistant_id)).json()[
        "job_id"
    ]
    job = client.get(f"/jobs/{job_id}", headers=auth).json()
    assert job["status"] == "failed" and job["error"]


def test_unknown_and_expired_job_is_404(client, auth, agent_env, redis):
    assert client.get("/jobs/job_nope", headers=auth).status_code == 404
    agent_env.model = scripted(answer("x"))
    job_id = client.post(
        "/jobs", headers=auth, json=job_body(make_assistant(client, auth))
    ).json()["job_id"]
    asyncio.run(redis.delete(f"job:{job_id}"))  # what the TTL does
    assert client.get(f"/jobs/{job_id}", headers=auth).status_code == 404


def test_job_respects_limits_and_auth(client, auth, agent_env):
    agent_env.model = scripted(answer("a"), answer("b"))
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"rate_limit_per_min": 1}
    )
    assert (
        client.post("/jobs", headers=auth, json=job_body(assistant_id)).status_code
        == 202
    )
    assert (
        client.post("/jobs", headers=auth, json=job_body(assistant_id)).status_code
        == 429
    )
    assert client.post("/jobs", json=job_body(assistant_id)).status_code == 401
    assert (
        client.post("/jobs", headers=auth, json=job_body("asst_nope")).status_code
        == 404
    )
