"""Test speaker selection and the speech queue without playing audio."""

import contextlib
import io
import unittest
from unittest.mock import Mock, call, patch

from pyttsx3.voice import Voice

from read_a_script import script_learner as learner


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.voices = [
            Voice("voice.a", "Alex", ["en_US"]),
            Voice("voice.b", "Alex", ["en_GB"]),
            Voice("voice.c", "Moira (English)", ["en_IE"]),
            Voice("voice.c", "Moira (English)", ["en_IE"]),
        ]
        self.engine = Mock()
        self.engine.getProperty.side_effect = {
            "voices": self.voices,
            "voice": "voice.a",
            "volume": 0.7,
        }.__getitem__
        self.init = self.enterContext(patch("pyttsx3.init", return_value=self.engine))
        self.config = {
            "options": {"rate": 145, "learning-method": "PAUSE_AND_DISPLAY"},
            "voices": {"_DEFAULT": "moira", "FIRST": "Alex", "SECOND": "voice.b"},
        }

    def reciter(self):
        with patch.object(learner.JouvenceParser, "parse"):
            return learner.ScriptReciter("sample.fountain", ["SECOND"], self.config)

    def test_list_voices_needs_no_script_and_keeps_duplicate_names(self):
        output = io.StringIO()
        with patch("sys.argv", ["script-learner", "-V"]), contextlib.redirect_stdout(
            output
        ):
            learner.main()
        self.assertIn("Alex (en_US)", output.getvalue())
        self.assertIn("Alex (en_GB)", output.getvalue())
        self.assertIn("voice.b", output.getvalue())
        self.assertEqual(output.getvalue().count("voice.c"), 1)
        self.engine.say.assert_not_called()

    def test_distinct_voices_share_one_engine(self):
        reciter = self.reciter()
        reciter.get_actor("FIRST").speak_line("First")
        reciter.get_actor("SECOND").silent_speak_line("Second")
        self.init.assert_called_once()
        self.engine.setProperty.assert_any_call("rate", 145)
        self.engine.assert_has_calls(
            [
                call.setProperty("voice", "voice.a"),
                call.say("First"),
                call.runAndWait(),
            ]
        )
        self.engine.setProperty.assert_any_call("voice", "voice.b")
        self.engine.assert_has_calls(
            [
                call.setProperty("volume", 0),
                call.say("Second"),
                call.setProperty("volume", 0.7),
                call.runAndWait(),
            ]
        )

    def test_missing_voice_falls_back_to_configured_default(self):
        self.config["voices"]["FIRST"] = "Unknown"
        self.reciter().get_actor("FIRST").speak_line("Line")
        self.engine.setProperty.assert_any_call("voice", "voice.c")

    def test_missing_configured_default_uses_engine_voice(self):
        self.config["voices"]["_DEFAULT"] = "Not installed"
        self.reciter().get_actor("OTHER").speak_line("Line")
        self.engine.setProperty.assert_any_call("voice", "voice.a")

    def test_disabled_stage_directions_are_not_queued(self):
        self.config["options"]["speak-action"] = False
        self.reciter().get_actor(learner.ACTION_CHARACTER).speak_line("Stage direction")
        self.engine.say.assert_not_called()

    def test_interactive_hint_uses_selected_voice(self):
        self.config["options"]["learning-method"] = "WAIT_FOR_INPUT"
        with patch("readchar.readchar", side_effect=["h", "n"]), contextlib.redirect_stdout(
            io.StringIO()
        ):
            self.reciter().get_actor("SECOND").read_line("Two words")
        self.engine.assert_has_calls(
            [call.setProperty("voice", "voice.b"), call.say("Two"), call.runAndWait()]
        )
