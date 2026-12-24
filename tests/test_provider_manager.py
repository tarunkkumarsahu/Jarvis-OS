import unittest
from pathlib import Path
from unittest.mock import patch

from config.settings import Settings
from providers.provider_manager import ProviderManager, ProviderUnavailableError


def make_settings(cloud_fallback=False, api_key=""):
    return Settings(
        ai_provider="ollama",
        ollama_model="qwen3:8b",
        ollama_host="http://localhost:11434",
        openai_api_key=api_key,
        openai_model="gpt-5.6",
        enable_cloud_fallback=cloud_fallback,
        max_tool_rounds=3,
        history_messages=8,
        conversation_id="test",
        database_path=Path("test.db"),
    )


class ProviderManagerTests(unittest.TestCase):
    def test_cloud_fallback_is_not_used_by_default(self):
        manager = ProviderManager(make_settings())
        with patch("providers.provider_manager.OllamaProvider") as local, \
             patch("providers.provider_manager.OpenAIProvider") as cloud:
            local.return_value.generate.side_effect = RuntimeError("offline")
            with self.assertRaises(ProviderUnavailableError):
                manager.generate([], "instructions")
            cloud.assert_not_called()

    def test_cloud_fallback_requires_explicit_setting_and_key(self):
        manager = ProviderManager(make_settings(cloud_fallback=True, api_key="test-key"))
        with patch("providers.provider_manager.OllamaProvider") as local, \
             patch("providers.provider_manager.OpenAIProvider") as cloud:
            local.return_value.generate.side_effect = RuntimeError("offline")
            cloud.return_value.generate.return_value = "cloud response"
            result = manager.generate([], "instructions")
            self.assertEqual(result, "cloud response")
            self.assertEqual(manager.last_provider, "openai")


if __name__ == "__main__":
    unittest.main()
