import io
import sys
import tempfile
import types
import wave
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from questions.models import Form, ListeningPassage, ListeningSegment
from questions.listening_tts import generate_passage_audio

class FakePiperVoice:
    @classmethod
    def load(cls, path):
        return cls()
    def synthesize_wav(self, text, wav_file, syn_config=None):
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\x00\x00" * 2205)

class ListeningTTSAdapterTests(TestCase):
    def test_segments_are_combined_into_a_real_wav_and_hashed(self):
        user = get_user_model().objects.create_user(username="tts-teacher", password="pass")
        form = Form.objects.create(owner=user, title="Listening", is_quiz=True)
        passage = ListeningPassage.objects.create(form=form, title="Dialogue", created_by=user)
        ListeningSegment.objects.create(passage=passage, position=1, speaker_label="Alice", text="Hello there.", voice_model="en_US/test.onnx", pause_after_ms=100)
        ListeningSegment.objects.create(passage=passage, position=2, speaker_label="Bob", text="Good morning.", voice_model="en_US/test.onnx", pause_after_ms=0)
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            voices = root / "voices"
            model_dir = voices / "en_US"
            model_dir.mkdir(parents=True)
            (model_dir / "test.onnx").write_bytes(b"fake model placeholder for mocked engine")
            (model_dir / "test.onnx.json").write_text("{}", encoding="utf-8")
            module = types.ModuleType("piper_tts")
            module.PiperVoice = FakePiperVoice
            module.SynthesisConfig = lambda **kwargs: kwargs
            with override_settings(MEDIA_ROOT=str(root / "media"), SIFO_TTS_VOICE_DIR=voices), patch.dict(sys.modules, {"piper_tts": module}):
                result = generate_passage_audio(passage)
                self.assertEqual(result["segments"], 2)
                self.assertEqual(result["voices"], 1)
                self.assertEqual(len(result["sha256"]), 64)
                with passage.audio.open("rb") as stream:
                    payload = stream.read()
                with wave.open(io.BytesIO(payload), "rb") as wav:
                    self.assertEqual(wav.getframerate(), 22050)
                    self.assertEqual(wav.getnframes(), 6615)
