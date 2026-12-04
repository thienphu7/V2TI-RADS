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

    both = build_engine_manager(Settings())
    assert [e.mode for e in both.status().engines] == [EngineMode.FAST, EngineMode.ACCURATE]
    demo = build_engine_manager(Settings(asr_modes="fast", asr_default_engine="accurate"))
    assert [e.mode for e in demo.status().engines] == [EngineMode.FAST]
    assert demo.default_mode is EngineMode.FAST


def test_a_mode_not_offered_cannot_be_activated() -> None:
    import pytest

    from app.core.config import Settings
    from app.core.errors import ModelNotReadyError
    from app.services.asr_engines import build_engine_manager

    demo = build_engine_manager(Settings(asr_modes="fast"))
    with pytest.raises(ModelNotReadyError):
        demo.activate_in_background(EngineMode.ACCURATE)
    with pytest.raises(ValueError, match="V2T_ASR_MODES"):
        build_engine_manager(Settings(asr_modes="slow"))
