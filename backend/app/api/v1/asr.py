"""ASR engine selection and the dictation WebSocket.

WebSocket ``/api/v1/reports/{report_id}/dictation[?profile_id=...]``: the client sends 16 kHz
mono PCM16 as binary frames and JSON control messages ``{"type": "pause" | "resume" | "stop"}``.
The server sends ``partial``, ``final`` (the stored segment), ``report`` (the updated case
view), ``command`` (a voice command for the UI to carry out), ``state`` and ``error``
messages. With the local engines audio never leaves this machine. In ``cloud`` mode (ADR 0011)
the pass is recorded and sent to the ASR API once at stop: no partials, no voice commands, and
``state`` messages ``transcribing`` (then ``fallback`` if the local engine takes over).

A client that wants its dictation to survive a lost connection names it (``session``) and counts the
bytes it sends. Messages then carry ``stored``: the position before which it can let go of its
audio. After a drop it connects again with the same name, the last ``stored`` as ``offset`` and the
bytes recorded so far as ``captured``; the first ``state`` message answers with ``received``, the
position to send from (services/dictation_live.py).
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status

from app.api.deps import (
    get_app_settings,
    get_engines,
    get_profile_user_id,
    get_session_user,
    require_user,
)
from app.core.errors import AppError
from app.domain.common.commands import DEFAULT_WAKE_WORD, Command, CommandGate, Routed
from app.messages.vi import ASR_ENGINE
from app.schemas.asr import ActiveEngineWrite, AsrStatus, CommandMode, EngineMode
from app.schemas.reports import SegmentSource
from app.services.asr_engines import AsrEngineManager, DictationVad
from app.services.dictation import (
    BYTES_PER_S,
    CloudAsrEngine,
    DictationSession,
    LineNotStoredError,
    PassSession,
)
from app.services.dictation_live import LiveDictation, LiveDictations
from app.services.interfaces import LocalAsrEngine
from app.services.reports import ReportService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["asr"])
Engines = Annotated[AsrEngineManager, Depends(get_engines)]
PARTIAL_INTERVAL_S = {EngineMode.FAST: 0.6, EngineMode.ACCURATE: 1.5}
FALLBACK_CHUNK = 3200  # 100 ms, the size the browser sends
ACK_BYTES = 2 * BYTES_PER_S  # a named dictation hears from the server every 2 s of audio


def _reason(err: Exception) -> str:
    """What went wrong, without values that may hold patient text."""
    return str(err) if isinstance(err, LineNotStoredError) else type(err).__name__


@router.get("/asr/engines", dependencies=[Depends(require_user)])
async def get_engines_status(engines: Engines) -> AsrStatus:
    """Engine states for the model selector."""
    return engines.status()


@router.put(
    "/asr/active-engine",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_user)],
)
async def put_active_engine(body: ActiveEngineWrite, engines: Engines) -> AsrStatus:
    """Switch engines; loading continues in the background (poll GET /asr/engines)."""
    engines.activate_in_background(body.mode)
    return engines.status()


@router.websocket("/reports/{report_id}/dictation")
async def dictation(
    websocket: WebSocket,
    report_id: str,
    profile_id: str | None = None,
    session_name: Annotated[str | None, Query(alias="session", pattern=r"^[\w-]{1,64}$")] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    captured: Annotated[int, Query(ge=0)] = 0,
    muted: bool = False,
) -> None:
    """Stream microphone audio into a report, read with the physician's voice profile if given.

    ``session``, ``offset``, ``captured`` and ``muted`` continue a dictation (module docstring).
    """
    service: ReportService = websocket.app.state.reports
    engines: AsrEngineManager = websocket.app.state.engines
    await websocket.accept()

    async def send(message: dict[str, object]) -> None:
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await websocket.send_text(json.dumps(message, ensure_ascii=False, default=str))

    try:
        # the browser sends the session cookie with the WebSocket handshake
        user = get_session_user(websocket)
        # a profile must be the user's own, and needs their consent (ADR 0009)
        user_id = get_profile_user_id(websocket, profile_id)
        service.get(report_id)
        if profile_id is not None:
            websocket.app.state.voices.current(profile_id, user_id)
        engine = engines.ready_engine()
    except AppError as err:
        await send({"type": "error", "code": err.code, "message": err.message})
        await websocket.close()
        return
    engine_name = engine.name
    mode = engines.status().active or EngineMode.FAST
    # an API engine (ADR 0011) transcribes the whole pass once, at stop
    cloud = bool(getattr(engine, "is_cloud", False))
    current = {"name": engine_name}

    def active_engine() -> LocalAsrEngine:
        # read per utterance, so switching modes takes effect without reconnecting
        eng = engines.ready_engine()
        current["name"] = eng.name
        return eng

    settings = get_app_settings(websocket)
    # commands need each utterance decoded as it ends: not in cloud mode
    wake_word = (
        (settings.voice_wake_word or DEFAULT_WAKE_WORD)
        if settings.voice_commands and not cloud
        else ""
    )
    window_s = settings.voice_command_window_s
    gate = CommandGate(wake_word, window_s)
    shadow = settings.voice_commands_shadow
    commands = (
        CommandMode.OFF if not wake_word else CommandMode.SHADOW if shadow else CommandMode.ON
    )
    # muted by the "dừng ghi" command: audio is still decoded so "tiếp tục ghi" is heard,
    # but nothing is written to the report
    flags = {"paused": False, "muted": muted}

    def stored_at(ended: datetime) -> dict[str, object]:
        """The position of a time in the audio, for a client that keeps its audio until then."""
        if session_name is None:
            return {}
        return {"stored": 2 * round((ended - began).total_seconds() * BYTES_PER_S / 2)}

    def listening_state() -> dict[str, object]:
        return {
            "type": "state",
            "state": "listening",
            "engine": engine_name,
            "commands": commands,
            "wake_word": wake_word,
        }

    async def on_partial(utterance: int, text: str) -> None:
        if not flags["muted"]:
            await send({"type": "partial", "utterance": utterance, "text": text})

    async def on_final(utterance: int, text: str, started: datetime, ended: datetime) -> None:
        routed = gate.route(text, started, ended)
        if routed.wake:
            # shadow runs are judged on these counts. Only the command name and a word count are
            # logged: after a misheard wake word ``heard`` is dictated report content, and logs
            # never hold patient text (the UI gets the words in the ``command`` message).
            name = routed.command or ("waiting" if routed.waiting else "unknown")
            words = len(routed.heard.split())
            logger.info("voice command %s%s (%d words)", name, " (shadow)" if shadow else "", words)
            if shadow:
                routed = Routed(before=text)
        if routed.before and not flags["muted"]:
            await store(utterance, routed.before, started, ended)
        if not routed.wake:
            return
        if routed.command in (Command.PAUSE_RECORDING, Command.RESUME_RECORDING):
            flags["muted"] = routed.command is Command.PAUSE_RECORDING
            listening = "muted" if flags["muted"] else "listening"
            await send(
                {
                    "type": "state",
                    "state": listening,
                    "engine": engine_name,
                    "commands": commands,
                    **stored_at(ended),
                }
            )
        await send(
            {
                "type": "command",
                "utterance": utterance,
                "name": routed.command,
                "heard": routed.heard,
                "waiting": routed.waiting,
                # what is left of the wait on the gate's clock: audio time, which stands still
                # while the microphone is paused
                "waiting_s": max(0.0, window_s - (session.now() - ended).total_seconds())
                if routed.waiting
                else 0.0,
                **stored_at(ended),
            }
        )
        if routed.after and not flags["muted"]:
            await store(utterance, routed.after, started, ended)

    async def store(utterance: int, text: str, started: datetime, ended: datetime) -> None:
        try:
            view = service.add_segment(
                report_id,
                text,
                SegmentSource.ASR,
                engine=current["name"],
                started_at=started,
                ended_at=ended,
                profile_id=profile_id,
                user_id=user_id,
                dictation=session_name,
                audio_end=cast(int | None, stored_at(ended).get("stored")),
            )
        except AppError as err:
            await send({"type": "error", "code": err.code, "message": err.message})
            return
        await send(
            {
                "type": "final",
                "utterance": utterance,
                "segment": view.transcript[-1].model_dump(mode="json"),
                **stored_at(ended),
            }
        )
        await send({"type": "report", "report": view.model_dump(mode="json")})

    async def on_error(code: str, message: str) -> None:
        await send({"type": "error", "code": code, "message": message})

    vad: DictationVad = websocket.app.state.vad

    def local_session(
        engine: Callable[[], LocalAsrEngine], interval: float, start: int
    ) -> DictationSession:
        return DictationSession(
            engine=engine,
            on_partial=on_partial,
            on_final=on_final,
            on_error=on_error,
            partial_interval_s=interval,
            vad=vad.config,
            has_speech=vad.has_speech,
            speech_prob=vad.speech_prob() if vad.speech_prob else None,
            clock=lambda: began,
            start=start,
        )

    async def on_state(state: str) -> None:
        await send({"type": "state", "state": state, "engine": engine_name})

    async def fallback(pcm: bytes, start: int) -> None:
        """Decode a pass the ASR API could not, with a loaded local engine."""
        local = engines.local_fallback()
        if local is None:
            await on_error("ASR_CLOUD_FAILED", ASR_ENGINE["cloud_failed"])
            return
        current["name"] = local.name
        replay = local_session(lambda: local, PARTIAL_INTERVAL_S[EngineMode.FAST], start)
        for i in range(0, len(pcm), FALLBACK_CHUNK):
            await replay.feed(pcm[i : i + FALLBACK_CHUNK])
            await asyncio.sleep(0)
        await replay.close()
        current["name"] = engine_name

    # the SLM reads the dictation once, after the session ends (see ReportService); begun before an
    # earlier session of the same dictation ends, so it never starts in between
    service.begin_dictation(report_id)
    live_dictations: LiveDictations = websocket.app.state.dictations
    key = (user.id if user else "", report_id, session_name or "")
    start = 0
    if session_name is not None:
        try:
            if live_dictations.transcribing(key):
                await on_state("transcribing")
            done = await live_dictations.take_over(key)
            start = max(offset, done, service.dictated_until(report_id, session_name))
        except BaseException:
            service.end_dictation(report_id)
            raise
    # time of the dictation's first byte: what was recorded while offline was said before now
    began = datetime.now(UTC) - timedelta(seconds=max(captured, start) / BYTES_PER_S)
    session: DictationSession | PassSession
    if cloud:
        session = PassSession(
            engine=lambda: cast(CloudAsrEngine, engines.ready_engine()),
            on_final=on_final,
            on_error=on_error,
            on_state=on_state,
            fallback=fallback,
            keyterms=service.keyterms(report_id),
            clock=lambda: began,
            start=start,
        )
    else:
        session = local_session(active_engine, PARTIAL_INTERVAL_S[mode], start)
    live = LiveDictation(session, lambda: service.end_dictation(report_id))
    if session_name is not None:
        live_dictations.add(key, live)
    ended = False  # by "stop", not by a lost connection
    unanswered = 0
    try:
        hello = listening_state()
        if session_name is not None:
            hello["received"] = start
        await send(hello)
        if start:  # lines stored while the client was away
            view = service.get(report_id)
            await send({"type": "report", "report": view.model_dump(mode="json")})
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect" or live.taken:
                break
            if message.get("bytes") is not None:
                if not flags["paused"]:
                    await session.feed(message["bytes"])
                    unanswered += len(message["bytes"])
                if session_name is not None and unanswered >= ACK_BYTES:
                    unanswered = 0
                    await send({"type": "ack", "stored": session.stored})
                    await asyncio.sleep(0)  # audio kept while offline arrives all at once
                continue
            control = json.loads(message.get("text") or "{}")
            kind = control.get("type")
            if kind == "pause":
                flags["paused"] = True
                if not cloud:  # a cloud pass goes on after the pause: one call at stop
                    await session.flush()
                await send({"type": "state", "state": "paused"})
            elif kind == "resume":
                flags["paused"] = flags["muted"] = False
                await send(listening_state())
            elif kind == "stop":
                await session.flush()
                ended = True  # not before: what could not be stored is asked for again
                await send({"type": "state", "state": "stopped", **stored_at(session.now())})
                break
    except WebSocketDisconnect:
        pass
    except Exception as err:
        # a line could not be stored: closed without "stopped", so a browser that named its
        # dictation connects again and sends it once more. No traceback: a database error
        # repeats the line.
        logger.error("Dictation of report %s broke off: %s", report_id, _reason(err))
    finally:
        if session_name is not None and not ended and not live.taken:
            live_dictations.hold(key, live)
        elif not live.taken:
            try:
                await live.close()
            finally:
                live_dictations.remove(key, live)
        with contextlib.suppress(RuntimeError):
            await websocket.close()
