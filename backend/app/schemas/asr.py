"""ASR engine status and selection."""

from enum import StrEnum

from pydantic import BaseModel


class EngineMode(StrEnum):
    """The dictation modes offered in the UI."""

    FAST = "fast"  # Zipformer on this machine, words as they are spoken
    # ElevenLabs over its API: the whole pass is transcribed once at stop (ADR 0011)
    ACCURATE = "accurate"


class EngineState(StrEnum):
    """Lifecycle of one local engine."""

    UNAVAILABLE = "unavailable"  # dependency or model files missing
    IDLE = "idle"
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"


class CommandMode(StrEnum):
    """Whether voice commands act in a dictation session (sent with its ``state`` messages)."""

    ON = "on"
    SHADOW = "shadow"  # recognised and logged only
    OFF = "off"


class EngineStatus(BaseModel):
    """One engine as shown in the model selector."""

    mode: EngineMode
    label: str
    model: str
    device: str
    state: EngineState
    message: str | None = None


class AsrStatus(BaseModel):
    """All engines plus the active one."""

    active: EngineMode | None
    engines: list[EngineStatus]


class ActiveEngineWrite(BaseModel):
    """Switch the dictation engine."""

    mode: EngineMode
