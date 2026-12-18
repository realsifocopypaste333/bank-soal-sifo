"""Offline multi-speaker Piper TTS synthesis for listening passages."""
from __future__ import annotations
import hashlib
import io
import wave
from pathlib import Path
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from questions.models import ListeningPassage

MAX_SEGMENTS = 100
MAX_TOTAL_TEXT = 30000
MAX_SEGMENT_TEXT = 6000

class ListeningTTSError(RuntimeError):
    pass

def _resolve_voice_model(name: str) -> Path:
    relative = Path(str(name or "").strip())
    if not name or relative.is_absolute() or ".." in relative.parts:
        raise ListeningTTSError("Voice model must be a safe relative path inside SIFO_TTS_VOICE_DIR.")
    root = Path(settings.SIFO_TTS_VOICE_DIR).resolve()
    model = (root / relative).resolve()
    try:
        model.relative_to(root)
    except ValueError:
        raise ListeningTTSError("Voice model path escapes the configured voice directory.") from None
    if model.suffix.lower() != ".onnx" or not model.is_file():
        raise ListeningTTSError(f"Voice model not found: {relative}")
    if not Path(str(model) + ".json").is_file():
        raise ListeningTTSError(f"Voice config not found: {relative}.json")
    return model

def generate_passage_audio(passage: ListeningPassage) -> dict:
    segments = list(passage.segments.all())
    if not segments:
        raise ListeningTTSError("Add at least one dialogue segment before generating audio.")
    if len(segments) > MAX_SEGMENTS:
        raise ListeningTTSError(f"A passage can contain at most {MAX_SEGMENTS} segments.")
    total_chars = sum(len(segment.text.strip()) for segment in segments)
    if total_chars == 0 or total_chars > MAX_TOTAL_TEXT:
        raise ListeningTTSError(f"Passage text must contain 1..{MAX_TOTAL_TEXT} characters.")
    for segment in segments:
        if not segment.text.strip() or len(segment.text) > MAX_SEGMENT_TEXT:
            raise ListeningTTSError(f"Segment {segment.pk} must contain 1..{MAX_SEGMENT_TEXT} characters.")
        if not 0.5 <= float(segment.length_scale) <= 2.0:
            raise ListeningTTSError(f"Segment {segment.pk} has an invalid speech rate.")

    try:
        from piper_tts import PiperVoice, SynthesisConfig
    except ImportError as exc:
        raise ListeningTTSError("Piper is not installed. Install piper-tts in this environment; no cloud or recorded-audio fallback is used.") from exc

    voice_cache = {}
    rendered = []
    wav_params = None
    for segment in segments:
        model_path = _resolve_voice_model(segment.voice_model)
        model_key = str(model_path)
        if model_key not in voice_cache:
            voice_cache[model_key] = PiperVoice.load(str(model_path))
        voice = voice_cache[model_key]
        segment_buffer = io.BytesIO()
        config = SynthesisConfig(length_scale=float(segment.length_scale), sentence_silence=0.0)
        with wave.open(segment_buffer, "wb") as wav_file:
            voice.synthesize_wav(segment.text.strip(), wav_file, syn_config=config)
        segment_buffer.seek(0)
        with wave.open(segment_buffer, "rb") as wav_file:
            params = wav_file.getparams()
            if wav_params is None:
                wav_params = params
            elif (params.nchannels, params.sampwidth, params.framerate, params.comptype) != (wav_params.nchannels, wav_params.sampwidth, wav_params.framerate, wav_params.comptype):
                raise ListeningTTSError("All dialogue voices must produce compatible WAV formats.")
            rendered.append((wav_file.readframes(wav_file.getnframes()), int(segment.pause_after_ms)))

    if not wav_params or not rendered:
        raise ListeningTTSError("Piper did not produce audio.")
    output = io.BytesIO()
    with wave.open(output, "wb") as combined:
        combined.setparams(wav_params)
        for index, (frames, pause_ms) in enumerate(rendered):
            combined.writeframes(frames)
            if index < len(rendered) - 1 and pause_ms:
                frame_count = int(wav_params.framerate * pause_ms / 1000)
                combined.writeframes(b"\x00" * frame_count * wav_params.nchannels * wav_params.sampwidth)
    audio_bytes = output.getvalue()
    if len(audio_bytes) <= 44:
        raise ListeningTTSError("Generated WAV is empty.")
    digest = hashlib.sha256(audio_bytes).hexdigest()
    passage.audio.save(f"passage-{passage.pk}.wav", ContentFile(audio_bytes), save=False)
    passage.audio_sha256 = digest
    passage.generated_at = timezone.now()
    passage.save(update_fields=["audio", "audio_sha256", "generated_at"])
    return {"passage_id": passage.pk, "audio_name": passage.audio.name, "bytes": len(audio_bytes), "sha256": digest, "segments": len(segments), "voices": len(voice_cache)}
