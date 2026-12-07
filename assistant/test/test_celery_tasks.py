import uuid

import pytest
import requests


NONEXISTENT_TASK_ID = 999999999

CRONTAB_SCHEDULE = {
    "minute": "0",
    "hour": "6",
    "day_of_week": "mon-fri",
    "timezone": "Europe/Kyiv",
}

INTERVAL_SCHEDULE = {"every": 30, "period": "minutes"}


def make_task_payload(**overrides):
    # enabled=False so test tasks are never picked up by celery beat
    payload = {
        "name": f"test_task_{uuid.uuid4()}",
        "task": "celery_service.tasks.trigger_logbook_analyze",
        "crontab": CRONTAB_SCHEDULE,
        "args": [],
        "kwargs": {"assistant_id": "test_assistant", "messages": ["test"]},
        "enabled": False,
        "one_off": False,
        "description": "Integration test task",
    }
    payload.update(overrides)
    return payload


@pytest.fixture()
def created_celery_task(base_url, headers):
    """Create a periodic task and delete it after the test."""
    resp = requests.post(f"{base_url}/celery-tasks", json=make_task_payload(), headers=headers)
    resp.raise_for_status()
    data = resp.json()
    yield data
    requests.delete(f"{base_url}/celery-tasks/{data['id']}", headers=headers)


class TestCreateCeleryTask:
    def test_create_with_crontab_returns_202(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/celery-tasks", json=make_task_payload(), headers=headers
        )
        assert resp.status_code == 202
        requests.delete(f"{base_url}/celery-tasks/{resp.json()['id']}", headers=headers)

    def test_create_response_shape(self, base_url, headers):
        payload = make_task_payload()
        resp = requests.post(f"{base_url}/celery-tasks", json=payload, headers=headers)
        data = resp.json()
        assert isinstance(data["id"], int)
        assert data["object"] == "celery.task"
        assert data["name"] == payload["name"]
        assert data["task"] == payload["task"]
        assert data["crontab"]["minute"] == "0"
        assert data["crontab"]["timezone"] == "Europe/Kyiv"
        assert data["interval"] is None
        assert data["kwargs"] == payload["kwargs"]
        assert data["enabled"] is False
        requests.delete(f"{base_url}/celery-tasks/{data['id']}", headers=headers)

    def test_create_with_interval_returns_202(self, base_url, headers):
        payload = make_task_payload(crontab=None, interval=INTERVAL_SCHEDULE)
        resp = requests.post(f"{base_url}/celery-tasks", json=payload, headers=headers)
        assert resp.status_code == 202
        data = resp.json()
        assert data["interval"] == INTERVAL_SCHEDULE
        assert data["crontab"] is None
        requests.delete(f"{base_url}/celery-tasks/{data['id']}", headers=headers)

    def test_create_without_schedule_returns_422(self, base_url, headers):
        payload = make_task_payload(crontab=None)
        resp = requests.post(f"{base_url}/celery-tasks", json=payload, headers=headers)
        assert resp.status_code == 422

    def test_create_with_both_schedules_returns_422(self, base_url, headers):
        payload = make_task_payload(interval=INTERVAL_SCHEDULE)
        resp = requests.post(f"{base_url}/celery-tasks", json=payload, headers=headers)
        assert resp.status_code == 422

    def test_create_duplicate_name_returns_422(self, base_url, headers, created_celery_task):
        payload = make_task_payload(name=created_celery_task["name"])
        resp = requests.post(f"{base_url}/celery-tasks", json=payload, headers=headers)
        assert resp.status_code == 422


class TestListCeleryTasks:
    def test_list_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/celery-tasks", headers=headers)
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers):
        resp = requests.get(f"{base_url}/celery-tasks", headers=headers)
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)
        assert "total" in data

    def test_list_contains_created_task(self, base_url, headers, created_celery_task):
        resp = requests.get(f"{base_url}/celery-tasks", headers=headers)
        ids = [task["id"] for task in resp.json()["data"]]
        assert created_celery_task["id"] in ids

    def test_list_filter_by_name(self, base_url, headers, created_celery_task):
        resp = requests.get(
            f"{base_url}/celery-tasks",
            params={"name": created_celery_task["name"]},
            headers=headers,
        )
        data = resp.json()
        assert data["total"] == 1
        assert data["data"][0]["id"] == created_celery_task["id"]

    def test_list_filter_by_enabled(self, base_url, headers, created_celery_task):
        resp = requests.get(
            f"{base_url}/celery-tasks", params={"enabled": "false"}, headers=headers
        )
        data = resp.json()
        assert all(task["enabled"] is False for task in data["data"])


class TestGetCeleryTask:
    def test_get_returns_200(self, base_url, headers, created_celery_task):
        task_id = created_celery_task["id"]
        resp = requests.get(f"{base_url}/celery-tasks/{task_id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == task_id
        assert data["object"] == "celery.task"
        assert data["name"] == created_celery_task["name"]

    def test_get_nonexistent_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/celery-tasks/{NONEXISTENT_TASK_ID}", headers=headers
        )
        assert resp.status_code == 404


class TestModifyCeleryTask:
    def test_modify_fields(self, base_url, headers, created_celery_task):
        task_id = created_celery_task["id"]
        resp = requests.post(
            f"{base_url}/celery-tasks/{task_id}",
            json={"description": "Updated description", "kwargs": {"key": "value"}},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["description"] == "Updated description"
        assert data["kwargs"] == {"key": "value"}

    def test_modify_replace_crontab_with_interval(self, base_url, headers, created_celery_task):
        task_id = created_celery_task["id"]
        resp = requests.post(
            f"{base_url}/celery-tasks/{task_id}",
            json={"interval": INTERVAL_SCHEDULE},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["interval"] == INTERVAL_SCHEDULE
        assert data["crontab"] is None

    def test_modify_with_both_schedules_returns_422(self, base_url, headers, created_celery_task):
        task_id = created_celery_task["id"]
        resp = requests.post(
            f"{base_url}/celery-tasks/{task_id}",
            json={"crontab": CRONTAB_SCHEDULE, "interval": INTERVAL_SCHEDULE},
            headers=headers,
        )
        assert resp.status_code == 422

    def test_modify_duplicate_name_returns_422(self, base_url, headers, created_celery_task):
        other_resp = requests.post(
            f"{base_url}/celery-tasks", json=make_task_payload(), headers=headers
        )
        other = other_resp.json()
        resp = requests.post(
            f"{base_url}/celery-tasks/{other['id']}",
            json={"name": created_celery_task["name"]},
            headers=headers,
        )
        assert resp.status_code == 422
        requests.delete(f"{base_url}/celery-tasks/{other['id']}", headers=headers)

    def test_modify_nonexistent_returns_404(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/celery-tasks/{NONEXISTENT_TASK_ID}",
            json={"description": "x"},
            headers=headers,
        )
        assert resp.status_code == 404


class TestDeleteCeleryTask:
    def test_delete_returns_200(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/celery-tasks", json=make_task_payload(), headers=headers
        )
        task_id = resp.json()["id"]
        del_resp = requests.delete(f"{base_url}/celery-tasks/{task_id}", headers=headers)
        assert del_resp.status_code == 200
        data = del_resp.json()
        assert data["id"] == str(task_id)
        assert data["object"] == "celery.task.deleted"
        assert data["deleted"] is True

    def test_deleted_task_not_found(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/celery-tasks", json=make_task_payload(), headers=headers
        )
        task_id = resp.json()["id"]
        requests.delete(f"{base_url}/celery-tasks/{task_id}", headers=headers)
        get_resp = requests.get(f"{base_url}/celery-tasks/{task_id}", headers=headers)
        assert get_resp.status_code == 404

    def test_delete_nonexistent_returns_404(self, base_url, headers):
        resp = requests.delete(
            f"{base_url}/celery-tasks/{NONEXISTENT_TASK_ID}", headers=headers
        )
        assert resp.status_code == 404
