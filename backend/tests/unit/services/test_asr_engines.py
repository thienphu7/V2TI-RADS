import asyncio

from app.adapters.asr.fake import FakeAsrEngine
from app.schemas.asr import EngineMode, EngineState
from app.services.asr_engines import AsrEngineManager, EngineSlot


def slots(fast: FakeAsrEngine, accurate: FakeAsrEngine) -> list[EngineSlot]:
    def slot(mode: EngineMode, engine: FakeAsrEngine) -> EngineSlot:
        return EngineSlot(mode=mode, label=mode, model=mode, device="-", factory=lambda: engine)

    return [slot(EngineMode.FAST, fast), slot(EngineMode.ACCURATE, accurate)]


def test_keep_loaded_switches_without_reloading() -> None:
    async def scenario() -> None:
        fast, accurate = FakeAsrEngine(), FakeAsrEngine()
        manager = AsrEngineManager(slots(fast, accurate), EngineMode.FAST, keep_loaded=True)
        manager.preload_in_background()
        for _ in range(50):
            if all(e.state is EngineState.READY for e in manager.status().engines):
                break
            await asyncio.sleep(0.01)
        assert fast.loaded and accurate.loaded
        manager.activate_in_background(EngineMode.ACCURATE)
        assert manager.status().active is EngineMode.ACCURATE
        assert manager.ready_engine() is accurate  # no await needed: already loaded

    asyncio.run(scenario())


def test_single_model_mode_unloads_the_other_engine() -> None:
    async def scenario() -> None:
        fast, accurate = FakeAsrEngine(), FakeAsrEngine()
        manager = AsrEngineManager(slots(fast, accurate), EngineMode.FAST, keep_loaded=False)
        await manager.activate(EngineMode.FAST)
        await manager.activate(EngineMode.ACCURATE)
        states = {e.mode: e.state for e in manager.status().engines}
        assert states == {EngineMode.FAST: EngineState.IDLE, EngineMode.ACCURATE: EngineState.READY}
        assert not fast.loaded and accurate.loaded

    asyncio.run(scenario())


def test_only_the_offered_modes_are_shown() -> None:
    from app.core.config import Settings
    from app.services.asr_engines import build_engine_manager

    both = build_engine_manager(Settings(_env_file=None))
    assert [e.mode for e in both.status().engines] == [EngineMode.FAST, EngineMode.ACCURATE]
    demo = build_engine_manager(
        Settings(_env_file=None, asr_modes="fast", asr_default_engine="accurate")
    )
    assert [e.mode for e in demo.status().engines] == [EngineMode.FAST]
    assert demo.default_mode is EngineMode.FAST


def test_a_mode_not_offered_cannot_be_activated() -> None:
    import pytest

    from app.core.config import Settings
    from app.core.errors import ModelNotReadyError
    from app.services.asr_engines import build_engine_manager

    demo = build_engine_manager(Settings(_env_file=None, asr_modes="fast"))
    with pytest.raises(ModelNotReadyError):
        demo.activate_in_background(EngineMode.ACCURATE)
    with pytest.raises(ValueError, match="V2R_ASR_MODES"):
        build_engine_manager(Settings(_env_file=None, asr_modes="slow"))


def test_accurate_mode_is_the_elevenlabs_api_and_needs_a_key() -> None:
    from app.core.config import Settings
    from app.services.asr_engines import build_engine_manager

    no_key = build_engine_manager(Settings(_env_file=None, asr_cloud_api_key=""))
    accurate = next(e for e in no_key.status().engines if e.mode is EngineMode.ACCURATE)
    assert accurate.state is EngineState.UNAVAILABLE
    assert "V2R_ASR_CLOUD_API_KEY" in (accurate.message or "")
    keyed = build_engine_manager(
        Settings(_env_file=None, asr_default_engine="accurate", asr_cloud_api_key="k")
    )
    assert keyed.default_mode is EngineMode.ACCURATE
    accurate = next(e for e in keyed.status().engines if e.mode is EngineMode.ACCURATE)
    assert accurate.state is EngineState.IDLE
    assert accurate.model == "elevenlabs-scribe_v2_medical"


def test_an_older_env_naming_cloud_means_accurate() -> None:
    from app.core.config import Settings
    from app.services.asr_engines import build_engine_manager

    old = build_engine_manager(
        Settings(
            _env_file=None,
            asr_modes="cloud,fast,accurate",
            asr_default_engine="cloud",
            asr_cloud_api_key="k",
        )
    )
    assert [e.mode for e in old.status().engines] == [EngineMode.FAST, EngineMode.ACCURATE]
    assert old.default_mode is EngineMode.ACCURATE


def test_loading_the_cloud_engine_keeps_the_local_fallback_loaded() -> None:
    async def scenario() -> None:
        fast, cloud = FakeAsrEngine(), FakeAsrEngine()
        manager = AsrEngineManager(
            [
                EngineSlot(EngineMode.FAST, "f", "f", "-", lambda: fast),
                EngineSlot(EngineMode.ACCURATE, "c", "c", "-", lambda: cloud, cloud=True),
            ],
            EngineMode.FAST,
            keep_loaded=False,
        )
        await manager.activate(EngineMode.FAST)
        await manager.activate(EngineMode.ACCURATE)
        assert fast.loaded and cloud.loaded
        assert manager.ready_engine() is cloud
        assert manager.local_fallback() is fast

    asyncio.run(scenario())


def test_no_fallback_when_no_local_engine_is_ready() -> None:
    cloud = FakeAsrEngine()
    manager = AsrEngineManager(
        [EngineSlot(EngineMode.ACCURATE, "c", "c", "-", lambda: cloud, cloud=True)],
        EngineMode.ACCURATE,
    )
    assert manager.local_fallback() is None
