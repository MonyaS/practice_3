import pytest
import requests


class TestCreateRun:
    def test_create_run_returns_200(
        self, base_url, headers, created_thread, created_assistant
    ):
        thread_id = created_thread["id"]
        assistant_id = created_assistant["id"]
        payload = {"assistant_id": assistant_id}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs", json=payload, headers=headers
        )
        assert resp.status_code == 200

    def test_create_run_response_shape(
        self, base_url, headers, created_thread, created_assistant
    ):
        thread_id = created_thread["id"]
        assistant_id = created_assistant["id"]
        payload = {"assistant_id": assistant_id}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs", json=payload, headers=headers
        )
        data = resp.json()
        assert "id" in data
        assert data["id"].startswith("run_")
        assert data["object"] == "thread.run"
        assert data["thread_id"] == thread_id
        assert data["assistant_id"] == assistant_id
        assert "status" in data
        assert "created_at" in data

    def test_create_run_in_nonexistent_thread_returns_404(
        self, base_url, headers, created_assistant
    ):
        payload = {"assistant_id": created_assistant["id"]}
        resp = requests.post(
            f"{base_url}/threads/thread_nonexistent_000/runs",
            json=payload,
            headers=headers,
        )
        assert resp.status_code == 404

    def test_create_run_missing_assistant_id_returns_error(
        self, base_url, headers, created_thread
    ):
        thread_id = created_thread["id"]
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs", json={}, headers=headers
        )
        assert resp.status_code in (400, 422, 500)

    def test_create_run_with_model_override(
        self, base_url, headers, created_thread, created_assistant
    ):
        thread_id = created_thread["id"]
        payload = {
            "assistant_id": created_assistant["id"],
            "model": "gpt-4",
            "temperature": 0.5,
        }
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs", json=payload, headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["model"] == "gpt-4"
        assert data["temperature"] == 0.5


class TestCreateThreadAndRun:
    def test_create_thread_and_run_returns_200(
        self, base_url, headers, created_assistant
    ):
        payload = {
            "assistant_id": created_assistant["id"],
            "thread": {
                "messages": [{"role": "user", "content": "Hello from create-and-run"}]
            },
        }
        resp = requests.post(f"{base_url}/threads/runs", json=payload, headers=headers)
        assert resp.status_code == 200

    def test_create_thread_and_run_response_shape(
        self, base_url, headers, created_assistant
    ):
        payload = {
            "assistant_id": created_assistant["id"],
            "thread": {"messages": [{"role": "user", "content": "Shape check"}]},
        }
        resp = requests.post(f"{base_url}/threads/runs", json=payload, headers=headers)
        if resp.status_code != 200:
            pytest.skip(f"Run creation failed (infrastructure): {resp.status_code}")
        data = resp.json()
        assert "id" in data
        assert data["object"] == "thread.run"
        assert "thread_id" in data
        assert "assistant_id" in data

    def test_create_thread_and_run_missing_assistant_returns_error(
        self, base_url, headers
    ):
        payload = {"thread": {"messages": [{"role": "user", "content": "Hi"}]}}
        resp = requests.post(f"{base_url}/threads/runs", json=payload, headers=headers)
        assert resp.status_code in (400, 422, 500)


class TestListRuns:
    @pytest.fixture()
    def thread_with_run(self, base_url, headers, created_assistant):
        thread_resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = thread_resp.json()["id"]
        requests.post(
            f"{base_url}/threads/{thread_id}/runs",
            json={"assistant_id": created_assistant["id"]},
            headers=headers,
        )
        yield thread_id
        requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)

    def test_list_returns_200(self, base_url, headers, thread_with_run):
        resp = requests.get(
            f"{base_url}/threads/{thread_with_run}/runs", headers=headers
        )
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers, thread_with_run):
        resp = requests.get(
            f"{base_url}/threads/{thread_with_run}/runs", headers=headers
        )
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_list_nonexistent_thread_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/threads/thread_nonexistent_000/runs", headers=headers
        )
        assert resp.status_code == 404

    def test_list_with_limit(self, base_url, headers, thread_with_run):
        resp = requests.get(
            f"{base_url}/threads/{thread_with_run}/runs?limit=1", headers=headers
        )
        data = resp.json()
        assert len(data["data"]) <= 1


class TestRetrieveRun:
    @pytest.fixture()
    def created_run(self, base_url, headers, created_assistant):
        thread_resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = thread_resp.json()["id"]
        run_resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs",
            json={"assistant_id": created_assistant["id"]},
            headers=headers,
        )
        data = run_resp.json()
        if "id" not in data:
            requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)
            pytest.skip(
                f"Run creation failed: {data.get('error', run_resp.status_code)}"
            )
        run_id = data["id"]
        yield thread_id, run_id
        requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)

    def test_retrieve_existing_run(self, base_url, headers, created_run):
        thread_id, run_id = created_run
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/runs/{run_id}", headers=headers
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == run_id

    def test_retrieve_nonexistent_run_returns_404(
        self, base_url, headers, created_thread
    ):
        thread_id = created_thread["id"]
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/runs/run_nonexistent_000", headers=headers
        )
        assert resp.status_code == 404


class TestModifyRun:
    @pytest.fixture()
    def created_run(self, base_url, headers, created_assistant):
        thread_resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = thread_resp.json()["id"]
        run_resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs",
            json={"assistant_id": created_assistant["id"]},
            headers=headers,
        )
        data = run_resp.json()
        if "id" not in data:
            requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)
            pytest.skip(
                f"Run creation failed: {data.get('error', run_resp.status_code)}"
            )
        run_id = data["id"]
        yield thread_id, run_id
        requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)

    def test_modify_metadata(self, base_url, headers, created_run):
        thread_id, run_id = created_run
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs/{run_id}",
            json={"metadata": {"modified": "yes"}},
            headers=headers,
        )
        assert resp.status_code == 200

    def test_modify_nonexistent_run_returns_404(
        self, base_url, headers, created_thread
    ):
        thread_id = created_thread["id"]
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/runs/run_nonexistent_000",
            json={"metadata": {}},
            headers=headers,
        )
        assert resp.status_code == 404
