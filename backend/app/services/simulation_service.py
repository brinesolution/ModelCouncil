from __future__ import annotations

import asyncio
from dataclasses import asdict, replace
from functools import lru_cache
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.schemas.simulation import (
    AgentProfileView,
    AgentTraitsView,
    AudienceView,
    ClaimView,
    ConversationView,
    DashboardAnalyticsView,
    DialogueStatsView,
    DriverShareView,
    EvaluationView,
    MarketView,
    NetworkEdgeView,
    NetworkMetricsView,
    NetworkNodeView,
    NetworkView,
    OpinionDiagnosticsView,
    PeopleGroupingView,
    PeopleView,
    PopulationPreviewView,
    PriceCurveView,
    PurchaseIntentDistributionView,
    RangesView,
    ReasonView,
    ReplayAgentStateView,
    ReplayCheckpointView,
    ReplayConversationEdgeView,
    SegmentView,
    SimulationPreviewRequest,
    SimulationPreviewResponse,
    SimulationPresetView,
    SimulationRunResponse,
    SimulationSummaryView,
    SocialMembershipView,
    TimelinePointView,
    TopicPressurePointView,
    WhatIfView,
    WordOfMouth,
)
from simulation.analytics.dashboard import build_dashboard_analytics
from simulation.analytics.drivers import explain_differences
from simulation.analytics.people import build_people, describe_population
from simulation.analytics.price_curve import build_price_curve
from simulation.analytics.segments import build_reasons, build_segments
from simulation.config.presets import PopulationPreset
from simulation.conversation.ledger import ProductLanguageContext
from simulation.conversation.replay_selector import select_replay_conversations
from simulation.conversation.render_pipeline import (
    DialoguePricing,
    DialogueRenderStats,
    render_conversation_ledger,
)
from simulation.engine import SimulationConfig, SimulationEngine, SimulationResult
from simulation.llm.base import close_provider
from simulation.market.dynamics import MarketConfig
from simulation.population.audience import Audience
from simulation.population.calibration import (
    PopulationCalibration,
    audience_share,
    load_calibration,
)
from simulation.population.excel_repository import ExcelTraitRepository
from simulation.population.generator import generate_population
from simulation.product.currency import price_in_inr
from simulation.product.knowledge import ProductKnowledge
from simulation.product.pricing import BillingCadence
from simulation.audit.logger import RunAuditSink
from backend.app.services import run_progress
from backend.app.services.added_providers import ADDED, WRITING_LIMITS
from backend.app.services.evaluation_service import (
    RepeatRuns,
    calibration_path,
    choose_evaluator,
    evaluate_for_run,
)
from backend.app.services.run_progress import RunCancelled, RunProgress
from backend.app.services.run_audit_service import (
    create_run_audit,
    emit_run_completed,
    emit_run_failed,
    finalize_run_audit,
)
from backend.app.services.simulation_config_service import resolve_effective_preset

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TRAIT_ROOT = PROJECT_ROOT / "data" / "traits"


def _preset_view(preset: PopulationPreset) -> SimulationPresetView:
    return SimulationPresetView(
        population_size=preset.population_size,
        base_k=preset.base_k,
        max_conversations_per_round=preset.max_conversations_per_round,
        initiator_rate=preset.initiator_rate,
        weak_tie_rate=preset.weak_tie_rate,
        simulated_minutes_per_round=preset.simulated_minutes_per_round,
    )


def build_simulation_preview(
    request: SimulationPreviewRequest,
) -> SimulationPreviewResponse:
    preset = resolve_effective_preset(request)
    product = _product_knowledge(request)

    return SimulationPreviewResponse(
        status="initialized",
        product_name=request.product.name,
        billing_cadence=product.resolved_billing_cadence,
        advanced_config_enabled=request.advanced_config is not None,
        preset=_preset_view(preset),
        rounds=request.rounds,
        dialogue_mode=request.dialogue_mode,
        seed=request.seed,
        note=(
            "Preview uses the same population and conversation preset that the full "
            "simulation endpoint will execute. Outputs are synthetic."
        ),
    )


async def run_simulation(request: SimulationPreviewRequest) -> SimulationRunResponse:
    audit = create_run_audit(request, run_kind="normal")
    progress = run_progress.start(request.run_id)
    try:
        preset, trait_source, product, result, repeats = await asyncio.to_thread(
            _simulate, request, audit, progress
        )
        settings = get_settings()
        # The model that judged the product also writes the conversations.
        writer = choose_evaluator(request, settings)
        provider = writer.provider if writer is not None else None
        local = writer is not None and writer.provider_id == "ollama"
        limits = {
            "concurrency": (
                settings.ollama_full_live_concurrency
                if local
                else settings.deepseek_render_concurrency
            ),
            "max_live_requests": (
                settings.ollama_max_live_requests_per_run
                if local
                else settings.deepseek_max_live_requests_per_run
            ),
            "cache_prime_requests": 0 if local else settings.deepseek_cache_prime_requests,
            "pricing": DialoguePricing(0.0, 0.0, 0.0)
            if local
            else DialoguePricing(
                cache_hit_usd_per_million=settings.deepseek_cache_hit_usd_per_million,
                cache_miss_usd_per_million=settings.deepseek_cache_miss_usd_per_million,
                output_usd_per_million=settings.deepseek_output_usd_per_million,
            ),
        }
        if writer is not None and writer.provider_id in ADDED:
            limits = WRITING_LIMITS
        try:
            writing = render_conversation_ledger(
                entries=result.conversations,
                dialogue_mode=request.dialogue_mode.value,
                provider=provider,
                product_context=ProductLanguageContext.from_product(product),
                language_source=writer.provider_id if writer is not None else "deepseek",
                audit=audit,
                **limits,
            )
            (rendered_entries, dialogue_stats), extras = await _together(
                writing, repeats, result, progress
            )
        finally:
            await close_provider(provider)
        result.conversations = rendered_entries
        result.uncertainty, result.what_if = extras

        response = build_run_response(
            request=request,
            preset=preset,
            trait_source=trait_source,
            product=product,
            result=result,
            dialogue_stats=dialogue_stats,
            llm_provider=writer.provider_id if writer is not None else None,
            llm_model=writer.model_id if writer is not None else None,
        )
        emit_run_completed(audit, response)
        finalize_run_audit(audit, status="completed", request=request, final_result=response)
        return response
    except RunCancelled:
        finalize_run_audit(audit, status="cancelled", request=request)
        raise
    except Exception as exc:
        emit_run_failed(audit, exc)
        finalize_run_audit(
            audit,
            status="failed",
            request=request,
            warnings=(f"{type(exc).__name__}: backend processing failed",),
        )
        raise
    finally:
        run_progress.finish(request.run_id)


async def _together(writing, repeats: RepeatRuns, result: SimulationResult, progress: RunProgress):
    """Write the conversations while the repeated launches finish in other processes."""
    progress.report("writing")
    tasks = [
        asyncio.ensure_future(writing),
        asyncio.ensure_future(asyncio.to_thread(repeats.finish_all, result)),
    ]
    waiting = set(tasks)
    try:
        while waiting:
            done, waiting = await asyncio.wait(
                waiting, timeout=0.3, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                task.result()  # stop at once if one of them failed
            progress.check()
            if waiting == {tasks[1]}:
                progress.report("repeating")
    except BaseException:
        tasks[0].cancel()
        repeats.cancel()
        raise
    return tasks[0].result(), tasks[1].result()


def build_run_response(
    *,
    request: SimulationPreviewRequest,
    preset: PopulationPreset,
    trait_source: str,
    product: ProductKnowledge,
    result: SimulationResult,
    dialogue_stats: DialogueRenderStats,
    llm_provider: str | None = None,
    llm_model: str | None = None,
) -> SimulationRunResponse:
    final = result.timeline[-1]
    return SimulationRunResponse(
        synthetic=True,
        status="completed",
        product_name=product.name,
        billing_cadence=product.resolved_billing_cadence,
        population_mode=request.population_mode,
        advanced_config_enabled=request.advanced_config is not None,
        dialogue_mode=request.dialogue_mode,
        llm_provider=llm_provider,
        llm_model=llm_model,
        rounds=request.rounds,
        seed=request.seed,
        preset=_preset_view(preset),
        summary=SimulationSummaryView(
            population_size=len(result.population),
            conversation_count=result.conversation_count,
            final_mean_opinion=final.mean_opinion,
            final_mean_purchase_intent=final.mean_purchase_intent,
            base_k=preset.base_k,
            final_aware_share=final.aware_share,
            final_buyer_share=final.buyer_share,
        ),
        timeline=[
            TimelinePointView(
                round=point.round_index,
                mean_opinion=point.mean_opinion,
                mean_purchase_intent=point.mean_purchase_intent,
                positive_share=point.positive_share,
                neutral_share=point.neutral_share,
                negative_share=point.negative_share,
                conversation_count=point.conversation_count,
                aware_share=point.aware_share,
                buyer_share=point.buyer_share,
            )
            for point in result.timeline
        ],
        network=_network_view(result.population, result.graph, result.network_metrics),
        selected_conversations=_conversation_views(result.conversations, result.population),
        dialogue_stats=_dialogue_stats_view(dialogue_stats),
        analytics=_dashboard_analytics_view(result),
        replay=_replay_views(
            result,
            round(request.launch_window_days * 1440 / request.rounds)
            if result.market is not None
            else preset.simulated_minutes_per_round,
        ),
        trait_source=trait_source,
        evaluation=_evaluation_view(result, product),
        market=_market_view(result, request),
        ranges=(
            RangesView(**asdict(result.uncertainty)) if result.uncertainty is not None else None
        ),
        segments=[
            SegmentView(**asdict(segment))
            for segment in build_segments(result.population, _verdicts(result))
        ],
        reasons=[
            ReasonView(**asdict(reason))
            for reason in build_reasons(result.population, _verdicts(result))
        ],
        people=(
            PeopleView(**build_people(result, request.rounds))
            if result.market is not None
            else None
        ),
        drivers=[
            DriverShareView(**asdict(driver))
            for driver in explain_differences(result.population, _verdicts(result))
        ],
        price_curve=(
            PriceCurveView(**asdict(curve))
            if (
                curve := build_price_curve(
                    result.evaluation.price_test if result.evaluation is not None else None,
                    final.mean_purchase_intent,
                    seed=request.seed,
                )
            )
            is not None
            else None
        ),
        what_if=WhatIfView(**asdict(result.what_if)) if result.what_if is not None else None,
        audience=_audience_view(request),
        rival=request.rival,
    )


def _verdicts(result: SimulationResult) -> dict:
    return result.evaluation.verdicts if result.evaluation is not None else {}


def _evaluation_view(
    result: SimulationResult, product: ProductKnowledge
) -> EvaluationView | None:
    evaluation = result.evaluation
    if evaluation is None:
        return None
    usage = evaluation.usage
    settings = get_settings()
    cost = (
        (
            usage.cache_hit_tokens * settings.deepseek_cache_hit_usd_per_million
            + max(0, usage.prompt_tokens - usage.cache_hit_tokens)
            * settings.deepseek_cache_miss_usd_per_million
            + usage.completion_tokens * settings.deepseek_output_usd_per_million
        )
        / 1_000_000
        if evaluation.provider == "deepseek"
        else 0.0
    )
    reading = evaluation.reading
    size = max(1, len(result.population))
    spread = result.market.claims if result.market is not None else ()
    return EvaluationView(
        source=evaluation.source,
        provider=evaluation.provider,
        model=evaluation.model,
        note=evaluation.note,
        direct_consumers=evaluation.direct_count,
        matched_consumers=evaluation.estimated_count,
        calls=usage.calls,
        failed_calls=usage.failed_calls,
        elapsed_ms=evaluation.elapsed_ms,
        estimated_cost_usd=cost,
        from_saved_replies=evaluation.from_saved_replies,
        product_summary=reading.summary if reading is not None else None,
        price_inr=product.price,
        typical_price_inr=reading.typical_price_inr if reading is not None else None,
        target_groups=list(reading.target_groups) if reading is not None else [],
        claims=[
            ClaimView(
                text=item.claim.text,
                topic=item.claim.topic,
                valence=item.claim.valence,
                stated=item.claim.stated,
                heard_share=item.heard_by / size,
                times_repeated=item.times_repeated,
            )
            for item in spread
        ],
    )


_WORK_NAMES = {
    "student": "students",
    "worker": "working people",
    "homemaker": "homemakers",
    "seeking_work": "people looking for work",
    "retired": "retired people",
}
_FAMILY_NAMES = {
    "baby": "youngest child 0-2",
    "child": "youngest child 3-11",
    "teenager": "youngest child 12-17",
    "grown_up": "grown-up children",
    "none": "no children",
}
_PLACE_NAMES = {1: "big cities", 2: "mid-size cities", 3: "small towns"}


def _audience(request: SimulationPreviewRequest) -> Audience | None:
    chosen = request.audience
    if chosen is None:
        return None
    return Audience(
        age_min=chosen.age_min,
        # The oldest option means no upper limit.
        age_max=120 if chosen.age_max >= 100 else chosen.age_max,
        work=tuple(chosen.work),
        family=tuple(chosen.family),
        budget=tuple(chosen.budget),
        places=tuple(sorted(chosen.places)),
    )


def _audience_view(request: SimulationPreviewRequest) -> AudienceView | None:
    audience = _audience(request)
    if audience is None:
        return None
    parts = []
    if audience.age_max < 120:
        parts.append(f"ages {audience.age_min}-{audience.age_max}")
    elif audience.age_min > 18:
        parts.append(f"ages {audience.age_min} and over")
    parts += [_WORK_NAMES[key] for key in audience.work]
    parts += [_FAMILY_NAMES[key] for key in audience.family]
    parts += [f"{key} budget" for key in audience.budget]
    parts += [_PLACE_NAMES[key] for key in audience.places]
    if not parts:
        return None
    return AudienceView(description=parts, adult_share=_adult_share(audience, request.seed))


def _adult_share(audience: Audience | None, seed: int) -> float:
    repository, _ = _trait_repository()
    calibration = _calibration()
    if audience is None or repository is None or calibration is None:
        return 1.0
    return audience_share(seed, repository.load_catalog(), calibration, audience)


def preview_population(request: SimulationPreviewRequest) -> PopulationPreviewView:
    """The people this request would ask. The same seed gives the same people."""
    audience = _audience(request)
    population, _ = _population(request, resolve_effective_preset(request).population_size)
    described = describe_population(population)
    described["groupings"] = [PeopleGroupingView(**item) for item in described["groupings"]]
    return PopulationPreviewView(
        size=len(population), adult_share=_adult_share(audience, request.seed), **described
    )


def _market_view(result: SimulationResult, request: SimulationPreviewRequest) -> MarketView | None:
    market = result.market
    if market is None:
        return None
    return MarketView(
        window_days=market.window_days,
        aware_from_advertising=market.aware_from_advertising,
        aware_from_people=market.aware_from_people,
        review_count=market.review_count,
        average_review_stars=market.average_review_stars,
        cancelled_count=market.cancelled_count,
        monthly=_is_monthly(result),
        advert_timing=request.advert_timing,
    )


def _is_monthly(result: SimulationResult) -> bool:
    reading = result.evaluation.reading if result.evaluation is not None else None
    return reading is not None and reading.billing_cadence == "monthly"


@lru_cache(maxsize=1)
def _calibration() -> PopulationCalibration | None:
    path = calibration_path()
    return load_calibration(path) if path.exists() else None


def _population(
    request: SimulationPreviewRequest, size: int, audit: RunAuditSink | None = None
):
    trait_repository, trait_source = _trait_repository()
    population = generate_population(
        size=size,
        seed=request.seed,
        traits=trait_repository,
        audit=audit,
        calibration=_calibration() if trait_repository is not None else None,
        audience=_audience(request),
    )
    return population, trait_source


# How much of the usual share of people starts a conversation in a round.
_TALK_LEVELS = {WordOfMouth.quiet: 0.5, WordOfMouth.normal: 1.0, WordOfMouth.lively: 1.8}


def _run_core_simulation(
    request: SimulationPreviewRequest,
    audit: RunAuditSink | None = None,
    progress: RunProgress | None = None,
) -> tuple[PopulationPreset, str, ProductKnowledge, SimulationResult]:
    """The launch with its ranges and what-if versions, before any wording."""
    progress = progress or RunProgress()
    preset, trait_source, product, result, repeats = _simulate(request, audit, progress)
    progress.report("repeating")
    result.uncertainty, result.what_if = repeats.finish_all(result)
    progress.check()
    return preset, trait_source, product, result


def _simulate(
    request: SimulationPreviewRequest, audit: RunAuditSink | None, progress: RunProgress
) -> tuple[PopulationPreset, str, ProductKnowledge, SimulationResult, RepeatRuns]:
    """The main launch. The extra launches are started too, but not waited for."""
    progress.report("people")
    preset = resolve_effective_preset(request)
    population, trait_source = _population(request, preset.population_size, audit)
    product = _product_knowledge(request)
    evaluation = evaluate_for_run(
        request, product, population, audit=audit, progress=progress
    )
    if evaluation.reading is not None:
        product = replace(
            product, billing_cadence=BillingCadence(evaluation.reading.billing_cadence)
        )
    config = SimulationConfig(
        rounds=request.rounds,
        seed=request.seed,
        k=preset.base_k,
        max_conversations_per_agent=preset.max_conversations_per_round,
        initiator_rate=min(1.0, preset.initiator_rate * _TALK_LEVELS[request.word_of_mouth]),
        weak_tie_rate=preset.weak_tie_rate,
        simulated_minutes_per_round=preset.simulated_minutes_per_round,
        checkpoint_limit=80,
    )
    market = MarketConfig(
        window_days=request.launch_window_days,
        advertising_reach=request.advertising_reach,
        advert_timing=request.advert_timing.value,
        monthly=evaluation.reading is not None and evaluation.reading.billing_cadence == "monthly",
    )
    repeat_count = get_settings().uncertainty_runs
    repeats = RepeatRuns(
        product=product,
        population=population,
        config=config,
        evaluation=evaluation,
        market=market,
        count=repeat_count,
        what_if=request.what_if and repeat_count > 0,
    )

    def on_round(done: int) -> None:
        progress.report("simulating", done, config.rounds)
        progress.check()

    try:
        result = SimulationEngine().run(
            product=product,
            population=population,
            config=config,
            audit=audit,
            evaluation=evaluation,
            market=market,
            on_round=on_round,
        )
        progress.check()
    except BaseException:
        repeats.cancel()
        raise
    return preset, trait_source, product, result, repeats


def _product_knowledge(request: SimulationPreviewRequest) -> ProductKnowledge:
    return ProductKnowledge(
        name=request.product.name,
        pitch=request.product.pitch,
        category=request.product.category,
        # Every price rule and model prompt below this point works in rupees.
        price=price_in_inr(
            request.product.price, request.product.currency, get_settings().fx_to_inr
        ),
        currency="INR",
        billing_cadence=request.product.billing_cadence,
        rival_name=request.rival.name if request.rival is not None else None,
        rival_price=(
            price_in_inr(request.rival.price, request.product.currency, get_settings().fx_to_inr)
            if request.rival is not None
            else None
        ),
    )


def _trait_repository() -> tuple[ExcelTraitRepository | None, str]:
    workbooks = (
        [
            path
            for path in TRAIT_ROOT.glob("*.xlsx")
            if not path.name.startswith("~$")
        ]
        if TRAIT_ROOT.exists()
        else []
    )
    if not workbooks:
        return None, "bootstrap"
    return ExcelTraitRepository(TRAIT_ROOT), "excel"


def _network_view(population, graph, metrics, limit: int = 80) -> NetworkView:
    sampled = population[:limit]
    sampled_ids = {agent.agent_id for agent in sampled}
    nodes = [
        NetworkNodeView(
            id=agent.agent_id,
            opinion=agent.state.overall_opinion,
            purchase_intent=agent.state.purchase_intent,
            influence=agent.traits.influence_power,
            segment=agent.occupation,
        )
        for agent in sampled
    ]
    edges = [
        NetworkEdgeView(
            source=int(source),
            target=int(target),
            similarity=float(data.get("similarity", 0.0)),
            weak_tie=bool(data.get("weak_tie", False)),
            social_layers=list(data.get("social_layers", ())),
            primary_layer=str(data.get("primary_layer", "social_affinity")),
        )
        for source, target, data in graph.edges(data=True)
        if source in sampled_ids and target in sampled_ids
    ][:240]
    if metrics is None:
        raise ValueError("simulation result is missing network distribution metrics")
    return NetworkView(
        nodes=nodes,
        edges=edges,
        metrics=NetworkMetricsView(**asdict(metrics)),
    )


def _agent_profile_view(agent) -> AgentProfileView:
    return AgentProfileView(
        agent_id=agent.agent_id,
        age=agent.age,
        occupation=agent.occupation,
        income_score=agent.income_score,
        monthly_income_inr=agent.context.household.monthly_income_inr,
        household_spend_per_person_inr=agent.context.household.spend_per_person_inr,
        youngest_child_age=agent.context.household.youngest_child_age,
        primary_language=agent.primary_language,
        locale=agent.locale,
        archetype_key=agent.context.archetype_key,
        demographic_key=agent.context.demographic.key,
        occupation_key=agent.context.occupation.key,
        memberships=SocialMembershipView(
            region_id=agent.context.memberships.region_id,
            city_id=agent.context.memberships.city_id,
            city_tier=agent.context.memberships.city_tier,
            locality_id=agent.context.memberships.locality_id,
            household_id=agent.context.memberships.household_id,
            workplace_id=agent.context.memberships.workplace_id,
            education_id=agent.context.memberships.education_id,
            online_interest_ids=list(agent.context.memberships.online_interest_ids),
        ),
        traits=AgentTraitsView(**agent.traits.as_dict()),
    )


def _conversation_views(entries, population=(), limit: int = 12) -> list[ConversationView]:
    selected = select_replay_conversations(entries, limit=limit)
    agents_by_id = {agent.agent_id: agent for agent in population}
    views: list[ConversationView] = []
    for entry in selected:
        agent_a = agents_by_id.get(entry.agent_a_id)
        agent_b = agents_by_id.get(entry.agent_b_id)
        if agent_a is None or agent_b is None:
            raise ValueError(
                f"Conversation {entry.conversation_id} references an agent missing from the run population."
            )
        topics = sorted(
            {
                topic
                for message in entry.result.messages
                for topic in message.topic_effects
            }
        )
        views.append(
            ConversationView(
                round=entry.round_index,
                conversation_id=entry.conversation_id,
                agent_a_id=entry.agent_a_id,
                agent_b_id=entry.agent_b_id,
                agent_a_profile=_agent_profile_view(agent_a),
                agent_b_profile=_agent_profile_view(agent_b),
                topics=topics,
                transcript=entry.result.transcript,
                language_source=entry.result.language_source,
                importance=entry.importance,
                llm_selected=entry.llm_selected,
            )
        )
    return views


def _dialogue_stats_view(stats: DialogueRenderStats) -> DialogueStatsView:
    return DialogueStatsView(
        total_conversations=stats.total_conversations,
        selected_for_llm=stats.selected_for_llm,
        llm_rendered=stats.llm_rendered,
        fallback_count=stats.fallback_count,
        background_count=stats.background_count,
        provider_available=stats.provider_available,
        provider_model=stats.provider_model,
        prompt_tokens=stats.prompt_tokens,
        prompt_cache_hit_tokens=stats.prompt_cache_hit_tokens,
        prompt_cache_miss_tokens=stats.prompt_cache_miss_tokens,
        completion_tokens=stats.completion_tokens,
        total_tokens=stats.total_tokens,
        cache_hit_ratio=stats.cache_hit_ratio,
        average_latency_ms=stats.average_latency_ms,
        max_latency_ms=stats.max_latency_ms,
        estimated_cost_usd=stats.estimated_cost_usd,
    )


def _dashboard_analytics_view(result: SimulationResult) -> DashboardAnalyticsView:
    analytics = build_dashboard_analytics(result)
    distribution = analytics.purchase_intent_distribution
    diagnostics = analytics.opinion_diagnostics
    return DashboardAnalyticsView(
        purchase_intent_distribution=PurchaseIntentDistributionView(
            low=distribution.low,
            medium=distribution.medium,
            high=distribution.high,
        ),
        opinion_diagnostics=OpinionDiagnosticsView(
            below_zero_share=diagnostics.below_zero_share,
            strong_negative_share=diagnostics.strong_negative_share,
            minimum=diagnostics.minimum,
            median=diagnostics.median,
            maximum=diagnostics.maximum,
            strong_negative_threshold=diagnostics.strong_negative_threshold,
        ),
        topic_pressure=[
            TopicPressurePointView(
                topic=point.topic,
                raw_score=point.raw_score,
                normalized_score=point.normalized_score,
                support_score=point.support_score,
                criticism_score=point.criticism_score,
                net_score=point.net_score,
                normalized_support=point.normalized_support,
                normalized_criticism=point.normalized_criticism,
            )
            for point in analytics.topic_pressure
        ],
    )


def _replay_views(
    result: SimulationResult,
    simulated_minutes_per_round: int,
) -> list[ReplayCheckpointView]:
    entry_by_id = {entry.conversation_id: entry for entry in result.conversations}
    views: list[ReplayCheckpointView] = []

    for checkpoint in result.checkpoints:
        sampled_ids = {state.agent_id for state in checkpoint.agent_states}
        active_edges: list[ReplayConversationEdgeView] = []
        for conversation_id in checkpoint.active_conversation_ids:
            entry = entry_by_id.get(conversation_id)
            if entry is None:
                continue
            if entry.agent_a_id not in sampled_ids or entry.agent_b_id not in sampled_ids:
                continue
            active_edges.append(
                ReplayConversationEdgeView(
                    conversation_id=conversation_id,
                    source=entry.agent_a_id,
                    target=entry.agent_b_id,
                )
            )

        views.append(
            ReplayCheckpointView(
                round=checkpoint.round_index,
                simulated_minutes=checkpoint.round_index
                * simulated_minutes_per_round,
                nodes=[
                    ReplayAgentStateView(
                        id=state.agent_id,
                        opinion=state.overall_opinion,
                        purchase_intent=state.purchase_intent,
                        confidence=state.confidence,
                        aware=state.aware,
                        adopted=state.adopted,
                    )
                    for state in checkpoint.agent_states
                ],
                active_conversations=active_edges,
            )
        )

    return views
