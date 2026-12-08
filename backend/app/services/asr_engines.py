"""Lifecycle of the local ASR engines: at most one model is loaded at a time."""

import asyncio
import importlib.util
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.adapters.asr.elevenlabs import ElevenLabsAsrEngine
from app.adapters.asr.phowhisper import PhoWhisperAsrEngine
from app.adapters.asr.speech_gate import SileroSpeechGate, SileroStream
from app.adapters.asr.zipformer import ZipformerAsrEngine
from app.core.config import Settings
from app.core.errors import ModelNotReadyError
from app.messages.vi import ASR_ENGINE
from app.schemas.asr import AsrStatus, EngineMode, EngineState, EngineStatus
from app.services.dictation import SpeechCheck, SpeechProb, VadConfig
from app.services.interfaces import LocalAsrEngine

logger = logging.getLogger(__name__)


@dataclass
class EngineSlot:
    """One selectable engine and its current state."""

    mode: EngineMode
    label: str
    model: str
    device: str
    factory: Callable[[], LocalAsrEngine] | None
    state: EngineState = EngineState.IDLE
    message: str | None = None
    engine: LocalAsrEngine | None = None
    # an API engine: holds no model in memory, so loading it never unloads a local one
    cloud: bool = False

    def __post_init__(self) -> None:
        """Engines without a factory are reported as not installed."""
        if self.factory is None:
            self.state = EngineState.UNAVAILABLE


class AsrEngineManager:
    """Loads the local engines and switches the active one.

    With ``keep_loaded`` every installed engine stays in memory, so switching modes is
    instant (both together need ~4.5 GB RAM and ~2 GB VRAM). Without it only the active
    engine is loaded and switching waits for the other model to load.
    """

    def __init__(
        self, slots: list[EngineSlot], default_mode: EngineMode, keep_loaded: bool = True
    ) -> None:
        """Register the engines; nothing is loaded yet."""
        self._slots = {s.mode: s for s in slots}
        self._active: EngineMode | None = None
        self._default = default_mode
        self._keep_loaded = keep_loaded
        self._lock = asyncio.Lock()
        self._tasks: list[asyncio.Task[None]] = []

    @property
    def default_mode(self) -> EngineMode:
        """Engine selected at start-up."""
        return self._default

    def status(self) -> AsrStatus:
        """States for the model selector."""
        return AsrStatus(
            active=self._active,
            engines=[
                EngineStatus(
                    mode=s.mode,
                    label=s.label,
                    model=s.model,
                    device=s.device,
                    state=s.state,
                    message=s.message,
                )
                for s in self._slots.values()
            ],
        )

    async def _load(self, slot: EngineSlot) -> None:
        async with self._lock:  # one model loads at a time
            if slot.state in (EngineState.UNAVAILABLE, EngineState.READY):
                return
            if not self._keep_loaded and not slot.cloud:
                for other in self._slots.values():
                    if other is not slot and other.engine is not None and not other.cloud:
                        await asyncio.to_thread(other.engine.unload)
                        other.engine = None
                        other.state = EngineState.IDLE
            assert slot.factory is not None
            slot.state, slot.message = EngineState.LOADING, None
            try:
                engine = slot.factory()
                await asyncio.to_thread(engine.load)
            except Exception as err:  # missing CUDA, corrupt files: shown to the user, not fatal
                logger.exception("Loading ASR engine %s failed", slot.mode)
                slot.state, slot.message = EngineState.ERROR, f"{type(err).__name__}: {err}"
                return
            slot.engine, slot.state = engine, EngineState.READY

    def _offered(self, mode: EngineMode) -> None:
        if mode not in self._slots:
            raise ModelNotReadyError(ASR_ENGINE["not_offered"], {"mode": mode.value})

    async def activate(self, mode: EngineMode) -> None:
        """Make ``mode`` the active engine, loading it if needed."""
        self._offered(mode)
        self._active = mode
        await self._load(self._slots[mode])

    def activate_in_background(self, mode: EngineMode) -> None:
        """Switch at once; a model that is not loaded yet loads in the background."""
        self._offered(mode)
        self._active = mode
        slot = self._slots[mode]
        if slot.state in (EngineState.IDLE, EngineState.ERROR):
            slot.state, slot.message = EngineState.LOADING, None
        self._tasks.append(asyncio.create_task(self._load(slot)))

    def preload_in_background(self) -> None:
        """Load the default engine first, then (with keep_loaded) the others."""
        self.activate_in_background(self._default)
        if self._keep_loaded:
            for slot in self._slots.values():
                if slot.mode is not self._default:
                    self._tasks.append(asyncio.create_task(self._load(slot)))

    def ready_engine(self) -> LocalAsrEngine:
        """The active engine if it is loaded."""
        if self._active is None:
            raise ModelNotReadyError("No ASR engine selected")
        slot = self._slots[self._active]
        if slot.engine is None or slot.state is not EngineState.READY:
            raise ModelNotReadyError(
                slot.message or f"{slot.label} is not ready", {"state": slot.state.value}
            )
        return slot.engine

    def local_fallback(self) -> LocalAsrEngine | None:
        """A loaded local engine, to decode a pass the cloud engine could not; None if none."""
        for slot in self._slots.values():
            if not slot.cloud and slot.engine is not None and slot.state is EngineState.READY:
                return slot.engine
        return None

    async def shutdown(self) -> None:
        """Unload everything."""
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for slot in self._slots.values():
            if slot.engine is not None:
                await asyncio.to_thread(slot.engine.unload)
                slot.engine = None


def _missing(module: str) -> bool:
    return importlib.util.find_spec(module) is None


@dataclass
class DictationVad:
    """How dictation sessions find utterances; built once, applied to every session."""

    config: VadConfig
    speech_prob: Callable[[], SpeechProb] | None = None  # one stream per session
    has_speech: SpeechCheck | None = None


def build_dictation_vad(settings: Settings) -> DictationVad:
    """Silero VAD when configured and faster-whisper is installed, else the energy VAD."""
    silero_ok = not _missing("faster_whisper")
    if settings.asr_vad == "silero" and silero_ok:
        from faster_whisper.vad import get_vad_model

        get_vad_model()  # load once at startup, not on the first utterance
        cfg = VadConfig(detector="silero", end_silence_ms=settings.asr_silero_end_silence_ms)
        logger.info("Dictation VAD: silero, end silence %d ms", cfg.end_silence_ms)
        return DictationVad(cfg, speech_prob=SileroStream)
    if settings.asr_vad == "silero":
        logger.warning("Silero VAD needs faster-whisper (uv sync --extra asr); using energy VAD")
    gate = (
        SileroSpeechGate(settings.asr_min_speech_ms)
        if settings.asr_min_speech_ms > 0 and silero_ok
        else None
    )
    cfg = VadConfig()
    logger.info(
        "Dictation VAD: energy, end silence %d ms, speech check %s",
        cfg.end_silence_ms,
        f"{settings.asr_min_speech_ms} ms" if gate else "off",
    )
    return DictationVad(cfg, has_speech=gate.has_speech if gate else None)


def build_engine_manager(settings: Settings) -> AsrEngineManager:
    """Create the two engines from settings, marking missing ones as unavailable."""
    zip_dir, pho_dir = settings.asr_zipformer_dir, settings.asr_phowhisper_dir
    fast_reason = (
        ASR_ENGINE["missing_package"].format(package="sherpa-onnx")
        if _missing("sherpa_onnx")
        else ASR_ENGINE["not_configured"].format(setting="V2T_ASR_ZIPFORMER_DIR")
        if not zip_dir
        else ASR_ENGINE["model_not_found"].format(file="model", path=zip_dir)
        if not Path(zip_dir).is_dir()
        else None
    )
    accurate_reason = (
        ASR_ENGINE["missing_package"].format(package="faster-whisper")
        if _missing("faster_whisper")
        else ASR_ENGINE["not_configured"].format(setting="V2T_ASR_PHOWHISPER_DIR")
        if not pho_dir
        else ASR_ENGINE["model_not_found"].format(file="model.bin", path=pho_dir)
        if not (Path(pho_dir) / "model.bin").is_file()
        else None
    )
    fast = EngineSlot(
        mode=EngineMode.FAST,
        label=ASR_ENGINE["fast_label"],
        model=ZipformerAsrEngine.name,
        device="CPU · FP32",
        factory=None
        if fast_reason
        else (
            lambda: ZipformerAsrEngine(
                zip_dir, settings.asr_zipformer_threads, hotwords=settings.asr_biasing
            )
        ),
        message=fast_reason,
    )
    accurate = EngineSlot(
        mode=EngineMode.ACCURATE,
        label=ASR_ENGINE["accurate_label"],
        model=PhoWhisperAsrEngine.name,
        device=f"{settings.asr_phowhisper_device.upper()} · {settings.asr_phowhisper_compute_type}",
        factory=None
        if accurate_reason
        else (
            lambda: PhoWhisperAsrEngine(
                pho_dir,
                settings.asr_phowhisper_device,
                settings.asr_phowhisper_compute_type,
                prompt=settings.asr_biasing,
            )
        ),
        message=accurate_reason,
    )
    cloud_key, cloud_model = settings.asr_cloud_api_key, settings.asr_cloud_model
    cloud = EngineSlot(
        mode=EngineMode.CLOUD,
        label=ASR_ENGINE["cloud_label"],
        model=f"elevenlabs-{cloud_model}",
        device="API · ElevenLabs",
        factory=(lambda: ElevenLabsAsrEngine(cloud_key, cloud_model, settings.asr_cloud_timeout_s))
        if cloud_key
        else None,
        message=None
        if cloud_key
        else ASR_ENGINE["not_configured"].format(setting="V2T_ASR_CLOUD_API_KEY"),
        cloud=True,
    )
    offered = offered_modes(settings.asr_modes)
    slots = [s for s in (cloud, fast, accurate) if s.mode in offered]
    default = EngineMode(settings.asr_default_engine)
    if default not in offered:
        default = slots[0].mode
    return AsrEngineManager(slots, default, keep_loaded=settings.asr_keep_loaded)


def offered_modes(value: str) -> set[EngineMode]:
    """The modes named in V2T_ASR_MODES (at least one; unknown names are refused)."""
    names = {part.strip() for part in value.split(",") if part.strip()}
    if not names:
        raise ValueError("V2T_ASR_MODES names no mode; use cloud, fast and/or accurate")
    try:
        return {EngineMode(n) for n in names}
    except ValueError as err:
        raise ValueError(f"V2T_ASR_MODES: {err}") from err
