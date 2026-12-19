import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from kadr_common.bus import InMemoryBus, KafkaPublisher, Publisher, ensure_topics
from kadr_platform.agentic.checkpoint import Checkpoints
from kadr_platform.cache import Cache, MemoryCache, RedisCache
from kadr_platform.db import create_engine, create_sessionmaker
from kadr_platform.keys import KeyRing
from kadr_platform.providers.embeddings import Embedder
from kadr_platform.providers.llm import LlmRouter
from kadr_platform.providers.mail import SmtpMailer
from kadr_platform.providers.payments import Zarinpal
from kadr_platform.providers.scanner import ClamdScanner
from kadr_platform.providers.sms import SmsSender, build_sms
from kadr_platform.providers.storage import S3Storage, Storage, build_storage
from kadr_platform.ratelimit import MemoryRateLimiter, RateLimiter, RedisRateLimiter
from kadr_platform.settings import Settings

CORE_TOPICS = (
    "core.user",
    "core.org",
    "core.member",
    "core.company",
    "core.application",
    "core.job",
    "core.message",
    "core.file",
    "core.document",
    "core.dsr",
    "core.consent",
    "core.entitlement",
    "core.subscription",
    "core.invoice",
    "core.connection",
    "core.calendar",
    "core.ai",
    "core.reference",
    "core.contact",
    "core.approval",
)


@dataclass
class Runtime:
    settings: Settings
    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]
    http: httpx.AsyncClient
    keys: KeyRing
    storage: Storage
    mailer: SmtpMailer
    llm: LlmRouter
    limiter: RateLimiter
    publisher: Publisher
    scanner: ClamdScanner | None = None
    sms: SmsSender | None = None
    embedder: Embedder | None = None
    payments: Zarinpal | None = None
    cache: Cache = field(default_factory=MemoryCache)
    checkpoints: Checkpoints | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    notify: asyncio.Event = field(default_factory=asyncio.Event)

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        publisher: Publisher | None = None,
        http: httpx.AsyncClient | None = None,
    ) -> Runtime:
        engine = create_engine(settings.database_url)
        sessionmaker = create_sessionmaker(engine)
        client = http or httpx.AsyncClient(
            timeout=30, headers={"User-Agent": "resana-platform/1"}, follow_redirects=False
        )
        limiter: RateLimiter = (
            RedisRateLimiter(settings.redis_url) if settings.redis_url else MemoryRateLimiter()
        )
        bus: Publisher
        if publisher is not None:
            bus = publisher
        elif settings.kafka_bootstrap:
            bus = KafkaPublisher(settings.kafka_bootstrap, "resana-platform")
        else:
            bus = InMemoryBus()
        return cls(
            settings=settings,
            engine=engine,
            sessionmaker=sessionmaker,
            http=client,
            keys=KeyRing(sessionmaker, settings.issuer),
            storage=build_storage(settings),
            mailer=SmtpMailer(settings),
            llm=LlmRouter(
                client,
                settings.llm_providers,
                repair_attempts=settings.ai_max_retries,
                patience_seconds=settings.llm_patience_seconds,
                deadline_seconds=settings.llm_deadline_seconds,
            ),
            limiter=limiter,
            cache=RedisCache(settings.redis_url) if settings.redis_url else MemoryCache(),
            checkpoints=Checkpoints(settings.database_url, settings.copilot_checkpointer),
            publisher=bus,
            scanner=ClamdScanner(settings.clamd_host, settings.clamd_port)
            if settings.clamd_host
            else None,
            sms=build_sms(settings, client),
            embedder=Embedder(client, settings.embedding_provider)
            if settings.embedding_provider and settings.embedding_provider.ready()
            else None,
            payments=Zarinpal(
                client,
                settings.zarinpal_merchant_id.get_secret_value(),
                sandbox=settings.zarinpal_sandbox,
            )
            if settings.zarinpal_merchant_id
            else None,
        )

    async def start(self) -> None:
        if isinstance(self.storage, S3Storage):
            await self.storage.ensure_bucket()
        if isinstance(self.publisher, KafkaPublisher) and self.settings.kafka_bootstrap:
            await ensure_topics(self.settings.kafka_bootstrap, CORE_TOPICS)
            await self.publisher.start()
        await self.keys.ensure()
        if self.checkpoints is not None:
            await self.checkpoints.saver()

    async def stop(self) -> None:
        if isinstance(self.publisher, KafkaPublisher):
            await self.publisher.stop()
        if isinstance(self.limiter, RedisRateLimiter):
            await self.limiter.close()
        if isinstance(self.cache, RedisCache):
            await self.cache.close()
        if self.checkpoints is not None:
            await self.checkpoints.close()
        await self.http.aclose()
        await self.engine.dispose()
