from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import pytest

from sync import config
from sync.config import Env, SyncConfig
from sync.garmin import GarminSession
from sync.pipeline import Pipeline
from sync.supa import SupaClient
from sync.tests.fakes import (
    GARMIN_KEY, OWNER, SERVICE_KEY, SUPA_URL, FakeGarmin, FakePostgrest,
)
from sync.tests.garmin_data import World

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)      # 09:00 Berlin, heute = 2026-11-29
TODAY = date(2026, 11, 29)


@pytest.fixture(autouse=True)
def _clean_secrets(monkeypatch: pytest.MonkeyPatch):
    config.clear_secrets()
    for name in config.REQUIRED_ENV:
        monkeypatch.delenv(name, raising=False)
    yield
    config.clear_secrets()


@pytest.fixture
def env() -> Env:
    return Env(garmin_key=GARMIN_KEY, supabase_url=SUPA_URL, service_key=SERVICE_KEY, owner_id=OWNER)


@pytest.fixture
def make_pipeline(env: Env, tmp_path: Path) -> Callable[..., tuple[Pipeline, FakeGarmin, FakePostgrest]]:
    def factory(world: World | None = None, *, pg: FakePostgrest | None = None, fake: FakeGarmin | None = None,
                cfg: SyncConfig | None = None, now: datetime = NOW, cache: Path | None = None):
        cfg = cfg or SyncConfig(pause_s=0.0)
        fake = fake or FakeGarmin(now=now.timestamp())
        if world is not None:
            world.install(fake)
        pg = pg or FakePostgrest()
        supa = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=pg, sleep=lambda s: None, retry_delays=(0, 0))
        token_cache = cache or (tmp_path / "token.json")
        pipe = Pipeline(
            env, cfg=cfg, supa=supa, clock=lambda: now, sleep=lambda s: None,
            garmin_factory=lambda: GarminSession(GARMIN_KEY, cfg, session=fake, token_cache=token_cache,
                                                 sleep=lambda s: None))
        return pipe, fake, pg
    return factory
