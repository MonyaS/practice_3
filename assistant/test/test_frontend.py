import pytest
import requests


class TestGetProviders:
    def test_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/providers", headers=headers)
        assert resp.status_code == 200

    def test_response_shape(self, base_url, headers):
        resp = requests.get(f"{base_url}/providers", headers=headers)
        data = resp.json()
        assert "services" in data
        assert isinstance(data["services"], list)

    def test_response_contains_expected_providers(self, base_url, headers):
        resp = requests.get(f"{base_url}/providers", headers=headers)
        services = resp.json()["services"]
        assert "openai" in services
        assert "gemini" in services
        assert "LlamaAi" in services

    def test_response_is_json(self, base_url, headers):
        resp = requests.get(f"{base_url}/providers", headers=headers)
        assert resp.headers["Content-Type"].startswith("application/json")


class TestGetModels:
    def test_openai_models_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=openai", headers=headers)
        assert resp.status_code == 200

    def test_gemini_models_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=gemini", headers=headers)
        assert resp.status_code == 200

    def test_llama_models_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=LlamaAi", headers=headers)
        assert resp.status_code == 200

    def test_openai_models_content(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=openai", headers=headers)
        data = resp.json()
        assert "models" in data
        assert "gpt-4" in data["models"]
        assert "gpt-3.5-turbo" in data["models"]

    def test_gemini_models_content(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=gemini", headers=headers)
        data = resp.json()
        assert "models" in data
        assert "gemini-2.5-flash" in data["models"]

    def test_llama_models_content(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=LlamaAi", headers=headers)
        data = resp.json()
        assert "models" in data
        assert "Llama4Scout" in data["models"]

    def test_unknown_provider_returns_empty_models(self, base_url, headers):
        resp = requests.get(f"{base_url}/models?provider=unknown_provider", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("models") == []
