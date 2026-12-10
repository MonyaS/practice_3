import pytest
import requests

PROMPT_PAYLOAD = {
    "text": "You are a helpful assistant.",
    "language": "en",
    "metadata": {},
}


class TestCreatePrompt:
    def test_create_returns_202(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        payload = {"text": "Test prompt", "language": "fr", "metadata": {}}
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts",
            json=payload,
            headers=headers,
        )
        assert resp.status_code == 202

    def test_create_response_shape(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        payload = {"text": "Shape test prompt", "language": "de", "metadata": {}}
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts",
            json=payload,
            headers=headers,
        )
        data = resp.json()
        assert "id" in data
        assert data["id"].startswith("pro_")
        assert data["text"] == "Shape test prompt"
        assert data["language"] == "de"

    def test_create_in_nonexistent_assistant_returns_404(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/assistants/assistant_nonexistent_000/prompts",
            json=PROMPT_PAYLOAD,
            headers=headers,
        )
        assert resp.status_code == 404

    def test_create_duplicate_language_returns_422(
        self, base_url, headers, created_assistant
    ):
        assistant_id = created_assistant["id"]
        # "en" prompt already exists from assistant creation fixture
        payload = {"text": "Another english prompt", "language": "en", "metadata": {}}
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts",
            json=payload,
            headers=headers,
        )
        assert resp.status_code == 422


class TestListPrompts:
    def test_list_returns_200(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/prompts", headers=headers
        )
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/prompts", headers=headers
        )
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_list_contains_created_prompt(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/prompts", headers=headers
        )
        data = resp.json()
        assert len(data["data"]) >= 1

    def test_list_nonexistent_assistant_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/assistants/assistant_nonexistent_000/prompts", headers=headers
        )
        assert resp.status_code == 404


class TestModifyPrompt:
    @pytest.fixture()
    def created_prompt(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        payload = {"text": "Modify me prompt", "language": "pl", "metadata": {}}
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts",
            json=payload,
            headers=headers,
        )
        return resp.json(), assistant_id

    def test_modify_text(self, base_url, headers, created_prompt):
        prompt, assistant_id = created_prompt
        prompt_id = prompt["id"]
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts/{prompt_id}",
            json={"text": "Updated prompt text", "language": "pl"},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["text"] == "Updated prompt text"

    def test_modify_nonexistent_returns_404(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts/pro_nonexistent_000",
            json={"text": "x", "language": "en"},
            headers=headers,
        )
        assert resp.status_code == 404


class TestDeletePrompt:
    @pytest.fixture()
    def assistant_with_two_prompts(self, base_url, headers, assistant_payload):
        # Create a fresh assistant with one prompt, then add a second
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]
        prompt_resp = requests.post(
            f"{base_url}/assistants/{assistant_id}/prompts",
            json={"text": "Extra prompt", "language": "uk", "metadata": {}},
            headers=headers,
        )
        extra_prompt_id = prompt_resp.json()["id"]
        yield assistant_id, extra_prompt_id
        requests.delete(f"{base_url}/assistants/{assistant_id}", headers=headers)

    def test_delete_extra_prompt(self, base_url, headers, assistant_with_two_prompts):
        assistant_id, prompt_id = assistant_with_two_prompts
        resp = requests.delete(
            f"{base_url}/assistants/{assistant_id}/prompts/{prompt_id}", headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == prompt_id
        assert data["object"] == "assistant.prompt.deleted"
        assert data["deleted"] is True

    def test_delete_last_prompt_returns_422(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]

        # Get the only prompt
        prompts_resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/prompts", headers=headers
        )
        prompt_id = prompts_resp.json()["data"][0]["id"]

        del_resp = requests.delete(
            f"{base_url}/assistants/{assistant_id}/prompts/{prompt_id}", headers=headers
        )
        assert del_resp.status_code == 422
        requests.delete(f"{base_url}/assistants/{assistant_id}", headers=headers)

    def test_delete_nonexistent_returns_404(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.delete(
            f"{base_url}/assistants/{assistant_id}/prompts/pro_nonexistent_000",
            headers=headers,
        )
        assert resp.status_code == 404


class TestPromptVariables:
    VAR_NAME = "pytest_prompt_var"

    @pytest.fixture(autouse=True)
    def cleanup(self, base_url, headers):
        yield
        requests.delete(f"{base_url}/prompt-variables/{self.VAR_NAME}", headers=headers)

    def test_create_returns_variable(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/prompt-variables",
            json={"name": self.VAR_NAME, "value": "first"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["object"] == "prompt.variable"
        assert data["name"] == self.VAR_NAME
        assert data["value"] == "first"

    def test_post_same_name_updates_value(self, base_url, headers):
        requests.post(
            f"{base_url}/prompt-variables",
            json={"name": self.VAR_NAME, "value": "first"},
            headers=headers,
        )
        resp = requests.post(
            f"{base_url}/prompt-variables",
            json={"name": self.VAR_NAME, "value": "second"},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["value"] == "second"

        list_data = requests.get(f"{base_url}/prompt-variables", headers=headers).json()
        matches = [v for v in list_data["data"] if v["name"] == self.VAR_NAME]
        assert len(matches) == 1
        assert matches[0]["value"] == "second"

    def test_list_response_shape(self, base_url, headers):
        requests.post(
            f"{base_url}/prompt-variables",
            json={"name": self.VAR_NAME, "value": "listed"},
            headers=headers,
        )
        resp = requests.get(f"{base_url}/prompt-variables", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["object"] == "list"
        assert any(v["name"] == self.VAR_NAME for v in data["data"])

    def test_delete_variable(self, base_url, headers):
        requests.post(
            f"{base_url}/prompt-variables",
            json={"name": self.VAR_NAME, "value": "to delete"},
            headers=headers,
        )
        resp = requests.delete(
            f"{base_url}/prompt-variables/{self.VAR_NAME}", headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["object"] == "prompt.variable.deleted"
        assert data["deleted"] is True

        list_data = requests.get(f"{base_url}/prompt-variables", headers=headers).json()
        assert not any(v["name"] == self.VAR_NAME for v in list_data["data"])

    def test_delete_nonexistent_returns_404(self, base_url, headers):
        resp = requests.delete(
            f"{base_url}/prompt-variables/nonexistent_var_000", headers=headers
        )
        assert resp.status_code == 404
