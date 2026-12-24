import unittest

from voice.wake_word import find_wake_model_key, is_wake_score_triggered


class WakeWordHelperTests(unittest.TestCase):
    def test_resolves_space_underscore_and_versioned_model_names(self):
        self.assertEqual(
            find_wake_model_key(["alexa", "hey_jarvis_v0.1"]),
            "hey_jarvis_v0.1",
        )
        self.assertEqual(
            find_wake_model_key(["hey jarvis"]),
            "hey jarvis",
        )

    def test_rejects_missing_model(self):
        with self.assertRaises(ValueError):
            find_wake_model_key(["alexa", "hey mycroft"])

    def test_applies_threshold_to_selected_model_only(self):
        scores = {
            "hey_jarvis_v0.1": 0.72,
            "alexa_v0.1": 0.99,
        }
        self.assertTrue(
            is_wake_score_triggered(scores, "hey_jarvis_v0.1", 0.60)
        )
        self.assertFalse(
            is_wake_score_triggered(scores, "hey_jarvis_v0.1", 0.80)
        )
        self.assertFalse(
            is_wake_score_triggered(scores, "missing_model", 0.10)
        )

    def test_threshold_is_bounded(self):
        self.assertTrue(is_wake_score_triggered({"jarvis": 0.99}, "jarvis", 5.0))
        self.assertFalse(is_wake_score_triggered({"jarvis": 0.01}, "jarvis", -1.0) is False)


if __name__ == "__main__":
    unittest.main()
