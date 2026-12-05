from dataclasses import dataclass
from io import BytesIO
import logging
from pathlib import Path
import tempfile
import wave

from app.config import Settings
from app.errors import AppError
from app.schemas import TranscriptSegment

logger = logging.getLogger(__name__)

SUPPORTED_AUDIO_EXTENSIONS = frozenset({"wav", "mp3", "m4a", "ogg", "flac", "webm"})


@dataclass
class AudioTranscriptionResult:
    segments: list[TranscriptSegment]
    duration_seconds: float | None
    provider: str


def _wav_duration(audio_bytes: bytes) -> float | None:
    try:
        with wave.open(BytesIO(audio_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 2)
    except Exception:
        return None
    return None


class AudioTranscriptionService:
    """Converts meeting audio into timestamped, speaker-attributed transcript segments."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.provider = self._resolve_provider()

    def _resolve_provider(self) -> str:
        req = self.settings.stt_provider
        if req != "auto":
            return req
        if self.settings.groq_api_key and self.settings.groq_api_key.get_secret_value():
            return "groq"
        for mod_name, label in (("faster_whisper", "faster_whisper"), ("whisper", "whisper")):
            try:
                __import__(mod_name)
                return label
            except ImportError:
                continue
        return "local"

    def transcribe(self, filename: str, audio_bytes: bytes) -> AudioTranscriptionResult:
        if not audio_bytes:
            raise AppError(422, "empty_audio", "The uploaded audio file is empty.")
        ext = Path(filename).suffix.lower().lstrip(".")
        if ext not in SUPPORTED_AUDIO_EXTENSIONS:
            raise AppError(
                415,
                "unsupported_audio",
                f"Supported audio formats: {', '.join(sorted(SUPPORTED_AUDIO_EXTENSIONS))}.",
            )

        duration = _wav_duration(audio_bytes) if ext == "wav" else None

        if self.provider == "groq" and self.settings.groq_api_key:
            try:
                return self._transcribe_groq(filename, audio_bytes, duration)
            except Exception as exc:
                logger.warning("Groq Whisper transcription failed (%s); falling back.", exc)

        if self.provider == "faster_whisper":
            try:
                return self._transcribe_faster_whisper(ext, audio_bytes, duration)
            except Exception as exc:
                logger.warning("faster-whisper transcription failed (%s); falling back.", exc)

        if self.provider == "whisper":
            try:
                return self._transcribe_openai_whisper(ext, audio_bytes, duration)
            except Exception as exc:
                logger.warning("openai-whisper transcription failed (%s); falling back.", exc)

        if self.provider == "speech_recognition":
            try:
                return self._transcribe_speech_recognition(ext, audio_bytes, duration)
            except Exception as exc:
                logger.warning("SpeechRecognition transcription failed (%s); falling back.", exc)

        # Deterministic offline fallback when no STT backend/API key is configured
        dur_label = f"{duration:.1f}s" if duration is not None else "unknown duration"
        segments = [
            TranscriptSegment(
                turn_index=0,
                speaker="Speaker A",
                start_time=0.0,
                end_time=duration or 5.0,
                text=(
                    f"[Audio ingested: {filename} ({dur_label}). Configure GROQ_API_KEY or install "
                    "faster-whisper for live speech-to-text decoding.]"
                ),
            )
        ]
        return AudioTranscriptionResult(segments=segments, duration_seconds=duration, provider="local-metadata")

    def _transcribe_groq(self, filename: str, audio_bytes: bytes, duration: float | None) -> AudioTranscriptionResult:
        from groq import Groq

        client = Groq(api_key=self.settings.groq_api_key.get_secret_value(), timeout=120.0)
        resp = client.audio.transcriptions.create(
            file=(filename, audio_bytes),
            model="whisper-large-v3-turbo",
            response_format="verbose_json",
        )
        raw_segments = getattr(resp, "segments", None) or []
        resp_duration = getattr(resp, "duration", None) or duration
        segments: list[TranscriptSegment] = []
        if raw_segments:
            prev_end = 0.0
            speaker_idx = 0
            for idx, seg in enumerate(raw_segments):
                start = float(seg.get("start", 0.0) if isinstance(seg, dict) else getattr(seg, "start", 0.0))
                end = float(seg.get("end", start) if isinstance(seg, dict) else getattr(seg, "end", start))
                text = str(seg.get("text", "") if isinstance(seg, dict) else getattr(seg, "text", "")).strip()
                if not text:
                    continue
                # Switch speaker label on noticeable pause (> 1.2s) as lightweight diarization heuristic
                if idx > 0 and (start - prev_end) > 1.2:
                    speaker_idx = (speaker_idx + 1) % 4
                prev_end = end
                segments.append(TranscriptSegment(
                    turn_index=len(segments),
                    speaker=f"Speaker {chr(65 + speaker_idx)}",
                    start_time=round(start, 2),
                    end_time=round(end, 2),
                    text=text,
                ))
        else:
            full_text = (getattr(resp, "text", "") or "").strip()
            if full_text:
                segments.append(TranscriptSegment(
                    turn_index=0,
                    speaker="Speaker A",
                    start_time=0.0,
                    end_time=resp_duration,
                    text=full_text,
                ))
        return AudioTranscriptionResult(
            segments=segments,
            duration_seconds=round(float(resp_duration), 2) if resp_duration else None,
            provider="groq-whisper",
        )

    def _transcribe_faster_whisper(self, ext: str, audio_bytes: bytes, duration: float | None) -> AudioTranscriptionResult:
        from faster_whisper import WhisperModel

        model = WhisperModel(self.settings.whisper_model, device="cpu", compute_type="int8")
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            fw_segments, info = model.transcribe(tmp.name, vad_filter=True)
            segments: list[TranscriptSegment] = []
            prev_end = 0.0
            speaker_idx = 0
            for idx, seg in enumerate(fw_segments):
                text = seg.text.strip()
                if not text:
                    continue
                if idx > 0 and (seg.start - prev_end) > 1.2:
                    speaker_idx = (speaker_idx + 1) % 4
                prev_end = seg.end
                segments.append(TranscriptSegment(
                    turn_index=len(segments),
                    speaker=f"Speaker {chr(65 + speaker_idx)}",
                    start_time=round(seg.start, 2),
                    end_time=round(seg.end, 2),
                    text=text,
                ))
            dur = getattr(info, "duration", None) or duration
        return AudioTranscriptionResult(
            segments=segments,
            duration_seconds=round(float(dur), 2) if dur else None,
            provider="faster-whisper",
        )

    def _transcribe_openai_whisper(self, ext: str, audio_bytes: bytes, duration: float | None) -> AudioTranscriptionResult:
        import whisper

        model = whisper.load_model(self.settings.whisper_model)
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            result = model.transcribe(tmp.name)
        segments = [
            TranscriptSegment(
                turn_index=idx,
                speaker="Speaker A",
                start_time=round(float(seg.get("start", 0.0)), 2),
                end_time=round(float(seg.get("end", 0.0)), 2),
                text=str(seg.get("text", "")).strip(),
            )
            for idx, seg in enumerate(result.get("segments", []))
            if str(seg.get("text", "")).strip()
        ]
        return AudioTranscriptionResult(segments=segments, duration_seconds=duration, provider="openai-whisper")

    def _transcribe_speech_recognition(self, ext: str, audio_bytes: bytes, duration: float | None) -> AudioTranscriptionResult:
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        wav_bytes = audio_bytes
        if ext != "wav":
            from pydub import AudioSegment

            seg = AudioSegment.from_file(BytesIO(audio_bytes), format=ext)
            buf = BytesIO()
            seg.export(buf, format="wav")
            wav_bytes = buf.getvalue()
            duration = round(len(seg) / 1000.0, 2)

        with sr.AudioFile(BytesIO(wav_bytes)) as source:
            audio_data = recognizer.record(source)
        text = recognizer.recognize_google(audio_data)
        return AudioTranscriptionResult(
            segments=[TranscriptSegment(turn_index=0, speaker="Speaker A", start_time=0.0, end_time=duration, text=text)],
            duration_seconds=duration,
            provider="speech_recognition",
        )
