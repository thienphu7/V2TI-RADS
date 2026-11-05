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
