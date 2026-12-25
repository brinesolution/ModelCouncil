from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from typing import Any

import networkx as nx

from simulation.analytics.network_distribution import (
    NetworkDistributionMetrics,
    compute_network_distribution_metrics,
)
from simulation.analytics.social_dynamics import compute_social_dynamics_metrics
from simulation.behaviour.purchase import derive_purchase_intent
from simulation.conversation.discussion_policy import discussion_turn_novelty
from simulation.conversation.ledger import (
    ConversationLanguageContext,
    ConversationLedgerEntry,
)
from simulation.conversation.router import ConversationContext, ConversationRouter
from simulation.conversation.scheduler import schedule_conversations
from simulation.domain.agent import ConsumerAgent, ProductBeliefs, clamp01, copy_agents
from simulation.evaluation.models import ConsumerVerdict, ProductEvaluation
from simulation.market.dynamics import LaunchMarket, MarketConfig, MarketSummary
from simulation.network.knn_graph import build_knn_graph
from simulation.network.social_topology import edge_trust, update_relationship_after_conversation
from simulation.opinion.aggregator import TopicEvidence, aggregate_round_evidence
from simulation.opinion.dynamics_config import (
    DEFAULT_INFLUENCE_DYNAMICS,
    InfluenceDynamicsConfig,
)
from simulation.opinion.delta import AgentStateDelta
from simulation.product.baseline_evaluation import evaluate_baseline
from simulation.product.fit import ConsumerProductFit, consumer_product_fit
from simulation.product.knowledge import ProductKnowledge
from simulation.product.semantic_profile import (
    ProductSemanticProfile,
    build_product_semantic_profile,
)
from simulation.audit.logger import RunAuditSink, detail_sink


# How strongly later changes in belief move a panel-based chance of buying. The
# rule-based formula alone barely reacts to conversation. This is an assumption.
PANEL_INTENT_GAIN = 2.5


def logit(probability: float) -> float:
    bounded = min(0.97, max(0.002, probability))
    return math.log(bounded / (1.0 - bounded))


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    rounds: int = 20
    seed: int = 42
    k: int = 14
    max_conversations_per_agent: int = 2
    initiator_rate: float = 0.20
    weak_tie_rate: float = 0.05
    cooldown_rounds: int = 2
    simulated_minutes_per_round: int = 5
    checkpoint_limit: int = 80
    # Repeated runs only need the outcome, not the wording or the network report.
    outcome_only: bool = False

    def __post_init__(self) -> None:
        if self.rounds < 1:
            raise ValueError("rounds must be at least 1")
        if self.k < 1:
            raise ValueError("k must be at least 1")
        if self.max_conversations_per_agent < 1:
            raise ValueError("max conversations must be at least 1")
        if not 0.0 <= self.initiator_rate <= 1.0:
            raise ValueError("initiator_rate must be between 0 and 1")
        if not 0.0 <= self.weak_tie_rate <= 1.0:
            raise ValueError("weak_tie_rate must be between 0 and 1")
        if self.checkpoint_limit < 1:
            raise ValueError("checkpoint_limit must be at least 1")


@dataclass(frozen=True, slots=True)
class TimelinePoint:
    round_index: int
    mean_opinion: float
    mean_purchase_intent: float
    positive_share: float
    neutral_share: float
    negative_share: float
    conversation_count: int
    aware_share: float = 1.0
    buyer_share: float = 0.0


@dataclass(frozen=True, slots=True)
class ReplayAgentState:
    agent_id: int
    overall_opinion: float
    purchase_intent: float
    confidence: float
    aware: bool = True
    adopted: bool = False


@dataclass(frozen=True, slots=True)
class RoundCheckpoint:
    round_index: int
    agent_states: tuple[ReplayAgentState, ...]
    active_conversation_ids: tuple[str, ...]


@dataclass(slots=True)
class SimulationResult:
    synthetic: bool
    config: SimulationConfig
    population: list[ConsumerAgent]
    graph: nx.Graph
    timeline: list[TimelinePoint]
    network_metrics: NetworkDistributionMetrics | None = None
    conversations: list[ConversationLedgerEntry] = field(default_factory=list)
    checkpoints: list[RoundCheckpoint] = field(default_factory=list)
    evaluation: ProductEvaluation | None = None
    market: MarketSummary | None = None
    uncertainty: Any = None
    what_if: Any = None
    # Everybody's chance of buying before the launch moved it.
    initial_intents: dict[int, float] = field(default_factory=dict)

    @property
    def conversation_count(self) -> int:
        return len(self.conversations)


class SimulationEngine:
    def __init__(
        self,
        conversation_router: ConversationRouter | None = None,
        influence_dynamics: InfluenceDynamicsConfig | None = None,
    ):
        self.conversation_router = conversation_router or ConversationRouter()
        self.influence_dynamics = influence_dynamics or DEFAULT_INFLUENCE_DYNAMICS

    def run(
        self,
        product: ProductKnowledge,
        population: list[ConsumerAgent],
        config: SimulationConfig,
        *,
        audit: RunAuditSink | None = None,
        evaluation: ProductEvaluation | None = None,
        market: MarketConfig | None = None,
        on_round: Callable[[int], None] | None = None,
    ) -> SimulationResult:
        """Run the rounds.

        ``evaluation`` supplies model-based first reactions. ``market`` turns the
        rounds into a launch window. Leaving both out keeps the rule-based engine.
        ``on_round`` is told how many rounds are done, and may raise to stop the run.
        """
        if len(population) < 2:
            raise ValueError("simulation requires at least two consumers")

        agents = copy_agents(population)
        detail = detail_sink(audit)
        if audit is not None:
            audit.emit(
                "simulation.dynamics_configuration",
                {
                    "version": self.influence_dynamics.version,
                    "max_topic_delta": self.influence_dynamics.max_topic_delta,
                    "saturation_beta": self.influence_dynamics.saturation_beta,
                    "base_noise_std": self.influence_dynamics.base_noise_std,
                    "noise_floor": self.influence_dynamics.noise_floor,
                    "max_noise_to_signal_ratio": self.influence_dynamics.max_noise_to_signal_ratio,
                    "weak_tie_exploration_weight": self.influence_dynamics.weak_tie_exploration_weight,
                    "disagreement_information_weight": self.influence_dynamics.disagreement_information_weight,
                },
            )
        reading = evaluation.reading if evaluation is not None else None
        verdicts = evaluation.verdicts if evaluation is not None else {}
        product_profile = (
            reading.profile
            if reading is not None
            else build_product_semantic_profile(product, audit=audit)
        )
        product_fits = {
            agent.agent_id: consumer_product_fit(
                agent,
                product,
                product_profile,
                seed=config.seed,
                audit=detail,
                need_override=(
                    verdicts[agent.agent_id].need if agent.agent_id in verdicts else None
                ),
                reference_price_inr=(
                    reading.typical_price_inr if reading is not None else None
                ),
            )
            for agent in agents
        }
        self._initialize_baseline(
            agents,
            product,
            product_profile,
            product_fits,
            config.seed,
            audit=detail,
            verdicts=verdicts,
        )
        initial_intents = {agent.agent_id: agent.state.purchase_intent for agent in agents}
        initial_opinions = {
            agent.agent_id: agent.state.overall_opinion
            for agent in agents
        }
        graph = build_knn_graph(
            agents,
            k=config.k,
            weak_tie_rate=config.weak_tie_rate,
            seed=config.seed,
            audit=audit,
        )
        initial_network_metrics = (
            compute_network_distribution_metrics(graph)
            if audit is not None
            else None
        )
        if audit is not None:
            audit.emit(
                "network.distribution",
                {"stage": "initial", "metrics": asdict(initial_network_metrics)},
            )

        launch = (
            LaunchMarket(
                config=market,
                rounds=config.rounds,
                seed=config.seed,
                profile=product_profile,
                claims=reading.claims if reading is not None else (),
                verdicts=verdicts,
            )
            if market is not None
            else None
        )
        if launch is not None:
            launch.launch(agents)

        timeline = [self._timeline_point(0, agents, 0)]
        conversation_ledger: list[ConversationLedgerEntry] = []
        replay_ids = tuple(
            agent.agent_id for agent in agents[: min(config.checkpoint_limit, len(agents))]
        )
        checkpoints = [self._checkpoint(0, agents, replay_ids, ())]
        recent_topics_by_agent: dict[int, tuple[str, ...]] = {}
        recent_topics_by_edge: dict[tuple[int, int], tuple[str, ...]] = {}
        price_contexts = {
            agent_id: fit.price_context
            for agent_id, fit in product_fits.items()
            if fit.price_context is not None
        }

        for round_index in range(1, config.rounds + 1):
            if on_round is not None:
                on_round(round_index - 1)
            if launch is not None:
                launch.advertise(agents, round_index)
            snapshot = copy_agents(agents)
            if audit is not None:
                audit.emit(
                    "round.started",
                    {
                        "population_size": len(snapshot),
                        "mean_opinion": sum(agent.state.overall_opinion for agent in snapshot) / len(snapshot),
                        "mean_purchase_intent": sum(agent.state.purchase_intent for agent in snapshot) / len(snapshot),
                    },
                    round_index=round_index,
                )
            pairs = schedule_conversations(
                agents=snapshot,
                graph=graph,
                round_index=round_index,
                max_conversations_per_agent=config.max_conversations_per_agent,
                cooldown_rounds=config.cooldown_rounds,
                seed=config.seed,
                initiator_rate=config.initiator_rate,
                dynamics=self.influence_dynamics,
                audit=detail,
                only_aware_start=launch is not None,
            )

            evidence_by_listener: dict[int, list[TopicEvidence]] = defaultdict(list)
            interaction_counts: dict[int, int] = defaultdict(int)
            context = ConversationContext(
                snapshot=_by_id(snapshot),
                graph=graph,
                seed=config.seed,
                price_contexts=price_contexts,
                recent_topics_by_agent=dict(recent_topics_by_agent),
                recent_topics_by_edge=dict(recent_topics_by_edge),
                audit=detail,
                topic_weights=launch.topic_weights if launch is not None else None,
                write_text=not config.outcome_only,
            )
            round_topic_records: list[tuple[int, int, str]] = []

            for pair in pairs:
                result = self.conversation_router.generate(pair, context)
                if launch is not None:
                    result = launch.attach_claims(pair, result, context.snapshot)
                edge = graph.edges[pair.agent_a_id, pair.agent_b_id]
                conversation_ledger.append(
                    ConversationLedgerEntry(
                        round_index=round_index,
                        pair=pair,
                        result=result,
                        language_context=ConversationLanguageContext.from_agents(
                            context.snapshot[pair.agent_a_id],
                            context.snapshot[pair.agent_b_id],
                            agent_a_price_context=product_fits[pair.agent_a_id].price_context,
                            agent_b_price_context=product_fits[pair.agent_b_id].price_context,
                        ),
                        trust=float(edge.get("trust", 0.4)),
                        relationship_strength=float(
                            edge.get("relationship_strength", 0.4)
                        ),
                        similarity=float(edge.get("similarity", 0.3)),
                        weak_tie=bool(edge.get("weak_tie", False)),
                    )
                )
                interaction_counts[pair.agent_a_id] += 1
                interaction_counts[pair.agent_b_id] += 1
                self._record_graph_interaction(graph, pair.agent_a_id, pair.agent_b_id, round_index)

                for turn_index, message in enumerate(result.messages):
                    speaker = context.snapshot[message.speaker_id]
                    for topic, stance in message.topic_effects.items():
                        round_topic_records.append(
                            (message.speaker_id, message.listener_id, topic)
                        )
                        topic_evidence = TopicEvidence(
                            topic=topic,
                            stance=stance,
                            argument_strength=message.argument_strength,
                            trust=edge_trust(edge, message.listener_id),
                            relationship_strength=float(
                                edge.get("relationship_strength", 0.4)
                            ),
                            similarity=float(edge.get("similarity", 0.3)),
                            speaker_confidence=message.confidence,
                            speaker_knowledge=speaker.state.knowledge,
                            novelty=discussion_turn_novelty(turn_index),
                        )
                        evidence_by_listener[message.listener_id].append(topic_evidence)
                        if detail is not None:
                            detail.emit(
                                "evidence.created",
                                {
                                    "speaker_id": message.speaker_id,
                                    "listener_id": message.listener_id,
                                    "evidence": topic_evidence,
                                },
                                round_index=round_index,
                                conversation_id=pair.conversation_id,
                                agent_ids=[message.speaker_id, message.listener_id],
                            )

                update_relationship_after_conversation(
                    graph,
                    pair,
                    result,
                    context.snapshot,
                )

            if launch is not None:
                for agent_id, items in launch.review_evidence(snapshot, round_index).items():
                    evidence_by_listener[agent_id].extend(items)
                launch.update_social_proof(snapshot, graph)

            self._commit_topic_history(
                recent_topics_by_agent,
                recent_topics_by_edge,
                round_topic_records,
            )
            deltas = self._calculate_deltas(
                snapshot=snapshot,
                evidence_by_listener=evidence_by_listener,
                interaction_counts=interaction_counts,
                round_index=round_index,
                seed=config.seed,
                dynamics=self.influence_dynamics,
                audit=detail,
            )
            agents = self._commit_deltas(
                snapshot,
                deltas,
                product_fits,
                round_index=round_index,
                audit=detail,
            )
            if launch is not None:
                launch.spread_and_sell(agents, pairs, round_index)
            round_point = self._timeline_point(round_index, agents, len(pairs))
            timeline.append(round_point)
            checkpoints.append(
                self._checkpoint(
                    round_index,
                    agents,
                    replay_ids,
                    tuple(pair.conversation_id for pair in pairs),
                )
            )
            if audit is not None:
                audit.emit(
                    "round.completed",
                    {
                        "conversation_count": len(pairs),
                        "timeline": round_point,
                        "recent_topic_agents": len(recent_topics_by_agent),
                        "recent_topic_edges": len(recent_topics_by_edge),
                    },
                    round_index=round_index,
                )

        final_network_metrics = (
            initial_network_metrics
            if config.outcome_only
            else compute_network_distribution_metrics(graph)
        )
        if audit is not None:
            audit.emit(
                "network.distribution",
                {"stage": "final", "metrics": asdict(final_network_metrics)},
            )
            social_metrics = compute_social_dynamics_metrics(
                initial_opinions,
                agents,
                conversation_ledger,
            )
            audit.emit(
                "social_dynamics.summary",
                {
                    "mean_absolute_opinion_movement": social_metrics.mean_absolute_opinion_movement,
                    "median_absolute_opinion_movement": social_metrics.median_absolute_opinion_movement,
                    "upward_movers": social_metrics.upward_movers,
                    "downward_movers": social_metrics.downward_movers,
                    "unchanged_agents": social_metrics.unchanged_agents,
                    "initial_opinion_std": social_metrics.initial_opinion_std,
                    "final_opinion_std": social_metrics.final_opinion_std,
                    "mean_contact_opinion_gap": social_metrics.mean_contact_opinion_gap,
                    "selected_weak_tie_share": social_metrics.selected_weak_tie_share,
                },
            )

        return SimulationResult(
            synthetic=True,
            config=config,
            population=agents,
            graph=graph,
            timeline=timeline,
            network_metrics=final_network_metrics,
            conversations=conversation_ledger,
            checkpoints=checkpoints,
            evaluation=evaluation,
            market=launch.summary(agents) if launch is not None else None,
            initial_intents=initial_intents,
        )

    @staticmethod
    def _initialize_baseline(
        agents: list[ConsumerAgent],
        product: ProductKnowledge,
        product_profile: ProductSemanticProfile,
        product_fits: dict[int, ConsumerProductFit],
        seed: int,
        *,
        audit: RunAuditSink | None = None,
        verdicts: dict[int, ConsumerVerdict] | None = None,
    ) -> None:
        for agent in agents:
            verdict = (verdicts or {}).get(agent.agent_id)
            agent.state.beliefs = (
                ProductBeliefs(**verdict.beliefs)
                if verdict is not None
                else evaluate_baseline(
                    agent,
                    product,
                    seed,
                    profile=product_profile,
                    fit=product_fits[agent.agent_id],
                    audit=audit,
                )
            )
            agent.state.knowledge = clamp01(0.12 + 0.10 * agent.traits.logicality)
            agent.state.product_salience = max(agent.state.product_salience, 0.60)
            derive_purchase_intent(
                agent,
                fit=product_fits[agent.agent_id],
                audit=audit,
                round_index=0,
                phase="baseline",
            )
            if verdict is not None:
                product_fits[agent.agent_id] = replace(
                    product_fits[agent.agent_id],
                    intent_anchor=logit(verdict.buy_probability),
                    intent_baseline=logit(agent.state.purchase_intent),
                    intent_gain=PANEL_INTENT_GAIN,
                )
                derive_purchase_intent(
                    agent,
                    fit=product_fits[agent.agent_id],
                    audit=audit,
                    round_index=0,
                    phase="panel_baseline",
                )
            agent.state.normalize()
            if audit is not None:
                audit.emit(
                    "baseline.state_initialized",
                    {
                        "agent_id": agent.agent_id,
                        "state": agent.state,
                        "consumer_fit": product_fits[agent.agent_id],
                    },
                    round_index=0,
                    agent_ids=[agent.agent_id],
                )

    @staticmethod
    def _calculate_deltas(
        snapshot: list[ConsumerAgent],
        evidence_by_listener: dict[int, list[TopicEvidence]],
        interaction_counts: dict[int, int],
        round_index: int,
        seed: int,
        dynamics: InfluenceDynamicsConfig,
        audit: RunAuditSink | None = None,
    ) -> dict[int, AgentStateDelta]:
        deltas: dict[int, AgentStateDelta] = {}
        for agent in snapshot:
            evidence = evidence_by_listener.get(agent.agent_id, [])
            aggregation = aggregate_round_evidence(
                agent,
                evidence,
                max_topic_delta=dynamics.max_topic_delta,
                saturation_beta=dynamics.saturation_beta,
                noise_std=dynamics.base_noise_std,
                noise_floor=dynamics.noise_floor,
                max_noise_to_signal_ratio=dynamics.max_noise_to_signal_ratio,
                seed=seed + round_index * 1009,
                audit=audit,
                round_index=round_index,
            )
            conversations = interaction_counts.get(agent.agent_id, 0)
            delta = AgentStateDelta(
                belief_updates=aggregation.belief_updates,
                confidence_delta=aggregation.confidence_delta,
                knowledge_delta=min(0.04, conversations * 0.012),
                salience_delta=(-0.012 + min(0.04, conversations * 0.018)),
            )
            deltas[agent.agent_id] = delta
            if audit is not None:
                audit.emit(
                    "state.delta",
                    {
                        "agent_id": agent.agent_id,
                        "interaction_count": conversations,
                        "delta": delta,
                    },
                    round_index=round_index,
                    agent_ids=[agent.agent_id],
                )
        return deltas

    @staticmethod
    def _commit_deltas(
        snapshot: list[ConsumerAgent],
        deltas: dict[int, AgentStateDelta],
        product_fits: dict[int, ConsumerProductFit],
        *,
        round_index: int,
        audit: RunAuditSink | None = None,
    ) -> list[ConsumerAgent]:
        committed = copy_agents(snapshot)
        before_by_id = _by_id(snapshot)
        for agent in committed:
            delta = deltas[agent.agent_id]
            agent.state.beliefs.apply(delta.belief_updates)
            agent.state.confidence = clamp01(agent.state.confidence + delta.confidence_delta)
            agent.state.knowledge = clamp01(agent.state.knowledge + delta.knowledge_delta)
            agent.state.product_salience = clamp01(
                agent.state.product_salience + delta.salience_delta
            )
            derive_purchase_intent(
                agent,
                fit=product_fits[agent.agent_id],
                audit=audit,
                round_index=round_index,
                phase="round_commit",
            )
            agent.state.normalize()
            if audit is not None:
                audit.emit(
                    "state.committed",
                    {
                        "agent_id": agent.agent_id,
                        "before": before_by_id[agent.agent_id].state,
                        "after": agent.state,
                    },
                    round_index=round_index,
                    agent_ids=[agent.agent_id],
                )
        return committed

    @staticmethod
    def _commit_topic_history(
        recent_topics_by_agent: dict[int, tuple[str, ...]],
        recent_topics_by_edge: dict[tuple[int, int], tuple[str, ...]],
        records: list[tuple[int, int, str]],
        *,
        limit: int = 4,
    ) -> None:
        for speaker_id, listener_id, topic in records:
            for agent_id in (speaker_id, listener_id):
                history = recent_topics_by_agent.get(agent_id, ()) + (topic,)
                recent_topics_by_agent[agent_id] = history[-limit:]
            edge_key = tuple(sorted((speaker_id, listener_id)))
            edge_history = recent_topics_by_edge.get(edge_key, ()) + (topic,)
            recent_topics_by_edge[edge_key] = edge_history[-limit:]

    @staticmethod
    def _record_graph_interaction(
        graph: nx.Graph,
        agent_a_id: int,
        agent_b_id: int,
        round_index: int,
    ) -> None:
        edge = graph.edges[agent_a_id, agent_b_id]
        edge["last_interaction_round"] = round_index
        edge["interaction_count"] = int(edge.get("interaction_count", 0)) + 1

    @staticmethod
    def _checkpoint(
        round_index: int,
        agents: list[ConsumerAgent],
        replay_ids: tuple[int, ...],
        active_conversation_ids: tuple[str, ...],
    ) -> RoundCheckpoint:
        by_id = _by_id(agents)
        return RoundCheckpoint(
            round_index=round_index,
            agent_states=tuple(
                ReplayAgentState(
                    agent_id=agent_id,
                    overall_opinion=by_id[agent_id].state.overall_opinion,
                    purchase_intent=by_id[agent_id].state.purchase_intent,
                    confidence=by_id[agent_id].state.confidence,
                    aware=by_id[agent_id].state.aware,
                    adopted=by_id[agent_id].state.adopted,
                )
                for agent_id in replay_ids
            ),
            active_conversation_ids=active_conversation_ids,
        )

    @staticmethod
    def _timeline_point(
        round_index: int,
        agents: list[ConsumerAgent],
        conversation_count: int,
    ) -> TimelinePoint:
        size = len(agents)
        opinions = [agent.state.overall_opinion for agent in agents]
        purchases = [agent.state.purchase_intent for agent in agents]
        positive = sum(value > 0.20 for value in opinions) / size
        negative = sum(value < -0.20 for value in opinions) / size
        neutral = 1.0 - positive - negative
        return TimelinePoint(
            round_index=round_index,
            mean_opinion=sum(opinions) / size,
            mean_purchase_intent=sum(purchases) / size,
            positive_share=positive,
            neutral_share=neutral,
            negative_share=negative,
            conversation_count=conversation_count,
            aware_share=sum(agent.state.aware for agent in agents) / size,
            buyer_share=sum(agent.state.adopted for agent in agents) / size,
        )


def _by_id(agents: list[ConsumerAgent]) -> dict[int, ConsumerAgent]:
    return {agent.agent_id: agent for agent in agents}
