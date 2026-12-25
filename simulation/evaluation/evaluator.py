from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from simulation.audit.logger import RunAuditSink
from simulation.domain.agent import ConsumerAgent
from simulation.evaluation.consumer_panel import PANEL_VERSION, consumer_card, run_consumer_panel
from simulation.evaluation.affordability import limit_by_means
from simulation.evaluation.models import (
    AgeLimits,
    ConsumerVerdict,
    PriceTest,
    ProductClaim,
    ProductEvaluation,
    ProductReading,
)
from simulation.evaluation.product_reader import READER_VERSION, read_product, reader_payload
from simulation.evaluation.price_test import PRICE_TEST_VERSION, run_price_test
from simulation.llm.base import LLMProvider
from simulation.llm.failures import describe_failure
from simulation.product.knowledge import ProductKnowledge
from simulation.product.semantic_profile import ProductSemanticProfile


@dataclass(frozen=True, slots=True)
class PanelSettings:
    panel_size: int = 400
    batch_size: int = 16
    concurrency: int = 24
    # Local models use a shorter format and stricter checks.
    local: bool = False
    # People asked about other prices. Zero skips the price test.
    price_test_people: int = 0


async def evaluate_product(
    *,
    product: ProductKnowledge,
    population: list[ConsumerAgent],
    provider: LLMProvider,
    provider_id: str,
    model_id: str,
    seed: int,
    settings: PanelSettings = PanelSettings(),
    store: Path | None = None,
    audit: RunAuditSink | None = None,
    report: Callable[[str, int, int], None] | None = None,
) -> ProductEvaluation:
    """Read the product and collect first reactions from a consumer panel.

    Replies are saved per product, model, population and seed. A repeated seed
    therefore gives the same run, and a new seed asks the model again. Any failure
    returns a ``rules`` evaluation that explains itself; it never stops the run.
    """
    started = time.perf_counter()
    key = _key(product, population, provider_id, model_id, seed, settings)
    path = store / f"{key}.json" if store is not None else None
    saved = _load(path)
    if saved is not None:
        saved.elapsed_ms = (time.perf_counter() - started) * 1000
        _emit(audit, saved)
        return saved

    evaluation = ProductEvaluation(source="llm", provider=provider_id, model=model_id)
    tell = report or (lambda stage, done, total: None)
    try:
        tell("reading", 0, 1)
        reading = await read_product(
            product, provider, evaluation.usage, local=settings.local
        )
        evaluation.reading = reading
        tell("asking", 0, min(settings.panel_size, len(population)))
        verdicts = await run_consumer_panel(
            product=product,
            reading=reading,
            population=population,
            provider=provider,
            usage=evaluation.usage,
            seed=seed,
            panel_size=settings.panel_size,
            batch_size=settings.batch_size,
            concurrency=settings.concurrency,
            local=settings.local,
            report=lambda done, total: tell("asking", done, total),
        )
        evaluation.verdicts = limit_by_means(
            population, verdicts, price=product.price, billing=reading.billing_cadence
        )
        if settings.price_test_people > 0:
            tell("pricing", 0, 1)
            evaluation.price_test = await run_price_test(
                product=product,
                reading=reading,
                population=population,
                verdicts=evaluation.verdicts,
                provider=provider,
                usage=evaluation.usage,
                seed=seed,
                people=settings.price_test_people,
                batch_size=settings.batch_size,
                concurrency=settings.concurrency,
                local=settings.local,
            )
        _save(path, evaluation)
    except Exception as exc:
        evaluation = ProductEvaluation(
            source="rules",
            provider=provider_id,
            model=model_id,
            usage=evaluation.usage,
            note=describe_failure(exc, provider_id),
        )
    evaluation.elapsed_ms = (time.perf_counter() - started) * 1000
    _emit(audit, evaluation)
    return evaluation


def _key(product, population, provider_id, model_id, seed, settings) -> str:
    digest = hashlib.sha256()
    for part in (
        READER_VERSION,
        PANEL_VERSION,
        PRICE_TEST_VERSION,
        provider_id,
        model_id,
        str(seed),
        repr(settings),
        reader_payload(product),
        *(f"{agent.agent_id}:{consumer_card(agent)}" for agent in population),
    ):
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()[:40]


def _save(path: Path | None, evaluation: ProductEvaluation) -> None:
    if path is None or evaluation.reading is None:
        return
    payload = {
        "provider": evaluation.provider,
        "model": evaluation.model,
        "reading": asdict(evaluation.reading),
        "verdicts": {key: asdict(value) for key, value in evaluation.verdicts.items()},
        "price_test": asdict(evaluation.price_test) if evaluation.price_test else None,
    }
    temporary = path.with_name(f"{path.stem}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        temporary.unlink(missing_ok=True)  # a run must not fail because saving did


def _load(path: Path | None) -> ProductEvaluation | None:
    if path is None or not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        reading = raw["reading"]
        prices = raw["price_test"]
        return ProductEvaluation(
            source="llm",
            provider=raw["provider"],
            model=raw["model"],
            reading=ProductReading(
                profile=ProductSemanticProfile(**reading["profile"]),
                summary=reading["summary"],
                typical_price_inr=reading["typical_price_inr"],
                billing_cadence=reading["billing_cadence"],
                target_groups=tuple(reading["target_groups"]),
                claims=tuple(ProductClaim(**claim) for claim in reading["claims"]),
                age_limits=AgeLimits(**reading["age_limits"]),
            ),
            price_test=(
                PriceTest(
                    prices=tuple(prices["prices"]),
                    current=prices["current"],
                    answers={int(key): tuple(value) for key, value in prices["answers"].items()},
                )
                if prices
                else None
            ),
            verdicts={int(key): ConsumerVerdict(**value) for key, value in raw["verdicts"].items()},
            from_saved_replies=True,
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _emit(audit: RunAuditSink | None, evaluation: ProductEvaluation) -> None:
    if audit is None:
        return
    audit.emit(
        "evaluation.completed",
        {
            "source": evaluation.source,
            "provider": evaluation.provider,
            "model": evaluation.model,
            "reading": evaluation.reading,
            "direct_consumers": evaluation.direct_count,
            "matched_consumers": evaluation.estimated_count,
            "usage": evaluation.usage,
            "elapsed_ms": evaluation.elapsed_ms,
            "from_saved_replies": evaluation.from_saved_replies,
            "note": evaluation.note,
        },
    )
