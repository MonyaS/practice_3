from __future__ import annotations

import time

import pytest
import requests


class AssistantClient:
    def __init__(self, base_url, token):
        self.base_url = base_url
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def create_assistant(self, name, model, provider, prompt_text):
        payload = {
            "prompts": [{"language": "uk", "text": prompt_text}],
            "name": name,
            "model": model,
            "provider": provider,
        }
        response = requests.post(
            f"{self.base_url}/assistants", json=payload, headers=self.headers
        )
        response.raise_for_status()
        return response.json()

    def create_prompt_with_other_language(
        self, assistant_id, prompt_text, prompt_language
    ):
        payload = {"language": prompt_language, "text": prompt_text}
        response = requests.post(
            f"{self.base_url}/assistants/{assistant_id}/prompts",
            json=payload,
            headers=self.headers,
        )
        response.raise_for_status()
        return response.json()

    def run_thread(self, assistant_id, user_message, language="ru"):
        payload = {
            "assistant_id": assistant_id,
            "thread": {"messages": [{"role": "user", "content": user_message}]},
            "language": language,
        }
        response = requests.post(
            f"{self.base_url}/threads/runs", json=payload, headers=self.headers
        )
        response.raise_for_status()
        return response.json()

    def wait_for_run_completion(self, run_id, thread_id, timeout=30):
        start_time = time.time()
        while time.time() - start_time < timeout:
            # Assuming the endpoint to check run status exists
            response = requests.get(
                f"{self.base_url}/threads/{thread_id}/runs/{run_id}",
                headers=self.headers,
            )
            status = response.json().get("status")
            print(response.json())
            if status == "ready":
                return True
            if status == "failed":
                raise RuntimeError("Run failed on server")
            time.sleep(2)
        raise TimeoutError("LLM response timed out")

    def get_thread(self, thread_id):
        response = requests.get(
            f"{self.base_url}/threads/{thread_id}", headers=self.headers
        )
        response.raise_for_status()
        return response.json()

    def delete_assistant(self, assistant_id):
        response = requests.delete(
            f"{self.base_url}/assistants/{assistant_id}", headers=self.headers
        )
        response.raise_for_status()
        return response.json()


class TestAssistantFlow:
    @pytest.fixture(scope="class")
    def api(self):
        """Setup the API client blueprint."""
        base_url = "http://127.0.0.1:3010"
        token = "rvAmBU8wMdBV3iJTX3uU22hNZXNaC4/s+mZloQSmtG7eC9EjbuGZVFMwqUvx/SKZ"
        return AssistantClient(base_url, token)

    def test_full_interaction_lifecycle(self, api):
        # 1. Create Assistant
        assistant = api.create_assistant(
            name="Ассистент IT-STEP",
            model="gpt-4",
            provider="openai",
            prompt_text="Ти AI ассистен що повинен відповідати на запиттання щодо компанії. Обов'язково відповідай українською мовою.",
        )
        assistant_id = assistant["id"]
        assert assistant_id is not None

        # Add prompt in another language
        prompt_response = api.create_prompt_with_other_language(
            assistant_id,
            prompt_text="Ты — ИИ-ассистент, который должен отвечать на вопросы о компании. Ответ должен быть на русском языке.",
            prompt_language="ru",
        )
        assert prompt_response["language"] == "ru"
        assert (
            prompt_response["text"]
            == "Ты — ИИ-ассистент, который должен отвечать на вопросы о компании. ответ должен быть на русском языке."
        )

        # 2. Start Run
        run_info = api.run_thread(assistant_id, "Who are you?", "ru")

        thread_id = run_info["thread_id"]
        run_id = run_info["id"]

        # 3. Wait for LLM
        api.wait_for_run_completion(run_id, thread_id)

        # 4. Final Assertion
        thread_data = api.get_thread(thread_id)
        messages = thread_data.get("messages", [])

        # 5 Delete assistant after test
        api.delete_assistant(assistant_id)

        # Verify exact count of 2 (User + Assistant)
        assert len(messages) == 2, (
            f"Expected 2 messages in thread, found {len(messages)}"
        )

        # Validate content structure
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"
        print(messages[-1]["content"])
