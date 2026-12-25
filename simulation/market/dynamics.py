"""How a launch spreads: hear about it, talk about it, buy it, review it.

The opinion engine alone treats everybody as already knowing the product, so its
averages barely move. With this module on, a round is a slice of the launch window.
People start unaware, learn from advertising or from someone they know, repeat
specific points, and buy at a rate set by their own purchase intent. Buyers then
talk from experience and leave reviews that others read.

The weights below are modelling assumptions. They have not been fitted to sales data.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

import networkx as nx
import numpy as np

from simulation.conversation.models import ConversationPair, ConversationResult
from simulation.domain.agent import ConsumerAgent, clamp01, clamp_opinion
from simulation.evaluation.models import TOPICS, ConsumerVerdict, ProductClaim
from simulation.opinion.aggregator import TopicEvidence
from simulation.product.semantic_profile import ProductSemanticProfile


# The consumer panel is asked about buying within three months.
INTENT_HORIZON_DAYS = 90
ADVERT_TIMINGS = ("steady", "burst", "build")
# Share of subscribers who stop in a month: satisfied, and the extra for a bad experience.
MONTHLY_CANCEL_BASE = 0.05
MONTHLY_CANCEL_UNHAPPY = 0.45


@dataclass(frozen=True, slots=True)
class MarketConfig:
    window_days: int = 90
    # Share of people that advertising alone would reach by the end of the window.
    advertising_reach: float = 0.45
    launch_awareness: float = 0.06
    review_rate: float = 0.15
    review_exposure: float = 0.35
    # Largest lift, in log-odds, from seeing one's own circle buy.
    social_proof_lift: float = 0.8
    aware_salience: float = 0.62
    # steady spreads adverts evenly, burst puts most at the start, build ramps up.
    advert_timing: str = "steady"
    # A monthly product can be cancelled after buying.
    monthly: bool = False

    def __post_init__(self) -> None:
        if self.window_days < 1:
            raise ValueError("window_days must be at least 1")
        for name in ("advertising_reach", "launch_awareness", "review_rate", "review_exposure"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.advert_timing not in ADVERT_TIMINGS:
            raise ValueError(f"advert_timing must be one of {', '.join(ADVERT_TIMINGS)}")


@dataclass(frozen=True, slots=True)
class ClaimSpread:
    claim: ProductClaim
    heard_by: int
    times_repeated: int


@dataclass(slots=True)
class MarketSummary:
    window_days: int
    aware_count: int
    buyer_count: int
    aware_from_advertising: int
    aware_from_people: int
    review_count: int
    average_review_stars: float | None
    claims: tuple[ClaimSpread, ...]
    # Sum of everybody's chances rather than who happened to buy, so it is less noisy.
    expected_buyers: float = 0.0
    cancelled_count: int = 0
    # Agent id -> (round, agent id of the person who told them, or None for an advert).
    first_heard: dict[int, tuple[int, int | None]] = field(default_factory=dict)


class LaunchMarket:
    def __init__(
        self,
        *,
        config: MarketConfig,
        rounds: int,
        seed: int,
        profile: ProductSemanticProfile,
        claims: tuple[ProductClaim, ...] = (),
        verdicts: dict[int, ConsumerVerdict] | None = None,
    ) -> None:
        self.config = config
        self.rounds = rounds
        self.seed = seed
        self.profile = profile
        self.claims = claims
        self.verdicts = verdicts or {}
        self.known: dict[int, set[int]] = defaultdict(set)
        self.repeats: Counter[int] = Counter()
        self.quoted: set[int] = set()
        self.reviews: list[float] = []
        self.from_advertising = 0
        self.from_people = 0
        self.expected_buyers = 0.0
        self.cancelled = 0
        self.first_heard: dict[int, tuple[int, int | None]] = {}
        self.topic_weights = self._topic_weights()

    def _topic_weights(self) -> dict[str, float] | None:
        """Talk follows what the product raises and what decides it for people."""
        if not self.claims:
            return None
        raised = Counter()
        for claim in self.claims:
            raised[claim.topic] += claim.strength
        drivers = Counter(verdict.driver for verdict in self.verdicts.values())
        total = max(1, sum(drivers.values()))
        return {
            topic: 0.03 + 0.5 * min(1.0, raised[topic] / 1.2) + 1.2 * drivers[topic] / total
            for topic in TOPICS
        }

    # -- awareness -----------------------------------------------------------------

    def launch(self, agents: list[ConsumerAgent]) -> None:
        for agent in agents:
            agent.state.aware = False
            agent.state.product_salience = 0.15
        rng = self._rng("launch")
        # A launch needs at least a couple of people who know about it.
        count = max(2, int(round(len(agents) * self.config.launch_awareness)))
        weights = np.asarray([_reachability(agent) for agent in agents])
        for index in rng.choice(
            len(agents), size=min(count, len(agents)), replace=False, p=weights / weights.sum()
        ):
            self._inform_by_advert(agents[int(index)], rng, 0)

    def advertise(self, agents: list[ConsumerAgent], round_index: int) -> None:
        reach = min(0.995, self.config.advertising_reach)
        if reach <= 0:
            return
        rng = self._rng("adverts", round_index)
        draws = rng.random(len(agents))
        base = -math.log(1.0 - reach) / self.rounds * self._advert_weight(round_index)
        for agent, draw in zip(agents, draws, strict=True):
            if not agent.state.aware and draw < 1.0 - math.exp(-base * _reachability(agent)):
                self._inform_by_advert(agent, rng, round_index)

    def _advert_weight(self, round_index: int) -> float:
        """Advertising in this round against an even spread. The weights average 1."""
        if self.config.advert_timing == "steady" or self.rounds == 1:
            return 1.0
        # A burst spends about 70% in the first third of the window.
        shape = [math.exp(-3.6 * index / self.rounds) for index in range(self.rounds)]
        position = (
            round_index - 1 if self.config.advert_timing == "burst" else self.rounds - round_index
        )
        return self.rounds * shape[position] / sum(shape)

    def _inform_by_advert(
        self, agent: ConsumerAgent, rng: np.random.Generator, round_index: int
    ) -> None:
        self._make_aware(agent)
        self.first_heard[agent.agent_id] = (round_index, None)
        self.from_advertising += 1
        # Adverts carry the seller's own favourable points, never the doubts.
        selling_points = [
            index for index, claim in enumerate(self.claims) if claim.stated and claim.valence >= 0
        ]
        if selling_points:
            count = min(len(selling_points), int(rng.integers(1, 4)))
            chosen = rng.choice(selling_points, size=count, replace=False)
            self.known[agent.agent_id].update(int(index) for index in chosen)

    def _make_aware(self, agent: ConsumerAgent) -> None:
        agent.state.aware = True
        agent.state.product_salience = max(
            agent.state.product_salience, self.config.aware_salience
        )

    # -- conversation ----------------------------------------------------------------

    def attach_claims(
        self,
        pair: ConversationPair,
        result: ConversationResult,
        agents: dict[int, ConsumerAgent],
    ) -> ConversationResult:
        """Give each turn a specific point, and record who has now heard it.

        New information persuades more than something heard before.
        """
        if not self.claims:
            return result
        rng = self._rng("claims", pair.conversation_id)
        messages = []
        transcript = []
        used: set[int] = set()
        said: set[str] = set()
        for turn, message in enumerate(result.messages):
            topic, stance = next(iter(message.topic_effects.items()))
            speaker = agents[message.speaker_id]
            claim_index = self._pick_claim(speaker, topic, stance, used, rng)
            line = _plain_line(topic, stance, said, rng)
            text = line
            if claim_index is not None:
                used.add(claim_index)
                claim = self.claims[claim_index]
                listener_known = self.known[message.listener_id]
                is_new = claim_index not in listener_known
                listener_known.add(claim_index)
                self.known[message.speaker_id].add(claim_index)
                self.repeats[claim_index] += 1
                line = _claim_line(stance, speaker, said, rng)
                text = line.format(claim=claim.text)
                message = replace(
                    message,
                    argument_strength=clamp01(
                        message.argument_strength
                        * ((1.0 + 0.45 * claim.strength) if is_new else 0.65)
                    ),
                    claims=(claim.text,),
                )
            quote = self._own_words(speaker, topic, stance)
            if quote is not None:
                line = text = quote
            said.add(line)
            if turn == 1 and not speaker.state.aware:
                text = f"I had not heard of it before. {text}"
            if turn >= len(result.messages) - 2:
                text = f"{text} {_decision_text(speaker, rng)}".strip()
            messages.append(replace(message, text=text))
            transcript.append({"speaker_id": message.speaker_id, "text": text})
        return ConversationResult(
            conversation_id=result.conversation_id,
            messages=messages,
            transcript=transcript,
            language_source=result.language_source,
        )

    def _pick_claim(self, speaker, topic, stance, used, rng) -> int | None:
        def fits(index: int) -> bool:
            claim = self.claims[index]
            return index not in used and claim.topic == topic and claim.valence * stance >= 0

        options = [index for index in sorted(self.known[speaker.agent_id]) if fits(index)]
        if not options and speaker.state.aware:
            # People also raise doubts and points they worked out for themselves.
            chance = 0.25 + 0.45 * speaker.traits.logicality
            if rng.random() < chance:
                options = [index for index in range(len(self.claims)) if fits(index)]
        if not options:
            return None
        weights = np.asarray([0.1 + self.claims[index].strength for index in options])
        return int(options[int(rng.choice(len(options), p=weights / weights.sum()))])

    def _own_words(self, speaker: ConsumerAgent, topic: str, stance: float) -> str | None:
        """Use the sentence the panel gave for this person, once."""
        verdict = self.verdicts.get(speaker.agent_id)
        if verdict is None or not verdict.quote or speaker.agent_id in self.quoted:
            return None
        if speaker.state.adopted or verdict.driver not in {topic, "need"}:
            return None
        leaning = verdict.beliefs.get(verdict.driver, verdict.need - 0.5)
        if leaning * stance < 0:
            return None
        self.quoted.add(speaker.agent_id)
        return verdict.quote

    # -- end of round ------------------------------------------------------------------

    def review_evidence(
        self, agents: list[ConsumerAgent], round_index: int
    ) -> dict[int, list[TopicEvidence]]:
        if not self.reviews:
            return {}
        rng = self._rng("reviews", round_index)
        average = float(np.mean(self.reviews))
        weight = 1.0 - math.exp(-len(self.reviews) / 6.0)
        spread = float(np.std(self.reviews)) if len(self.reviews) > 1 else 0.5
        found: dict[int, list[TopicEvidence]] = {}
        for agent, draw in zip(agents, rng.random(len(agents)), strict=True):
            behaviour = agent.context.behaviour
            reads = self.config.review_exposure * (0.4 + 1.2 * behaviour.research_tendency)
            if not agent.state.aware or agent.state.adopted or draw >= reads:
                continue
            found[agent.agent_id] = [
                TopicEvidence(
                    topic=topic,
                    stance=clamp_opinion(average),
                    argument_strength=clamp01(0.75 * weight * (1.0 - 0.3 * min(1.0, spread))),
                    trust=behaviour.review_trust,
                    relationship_strength=0.2,
                    similarity=0.4,
                    speaker_confidence=0.7,
                    speaker_knowledge=0.9,
                    novelty=1.0,
                )
                for topic in ("quality", "trust")
            ]
        return found

    def update_social_proof(self, agents: list[ConsumerAgent], graph: nx.Graph) -> None:
        buyers = {
            agent.agent_id for agent in agents if agent.state.adopted and not agent.state.cancelled
        }
        if not buyers:
            return
        for agent in agents:
            degree = graph.degree(agent.agent_id)
            if not degree or agent.state.adopted:
                continue
            share = sum(other in buyers for other in graph.neighbors(agent.agent_id)) / degree
            social = agent.context.social
            agent.state.social_lift = (
                self.config.social_proof_lift
                * (0.5 * social.social_proof + 0.5 * social.peer_influence)
                * (1.0 - math.exp(-4.0 * share))
            )

    def spread_and_sell(
        self,
        agents: list[ConsumerAgent],
        pairs: list[ConversationPair],
        round_index: int,
    ) -> None:
        by_id = {agent.agent_id: agent for agent in agents}
        for pair in pairs:
            for agent_id, teller_id in (
                (pair.agent_a_id, pair.agent_b_id),
                (pair.agent_b_id, pair.agent_a_id),
            ):
                agent = by_id[agent_id]
                if not agent.state.aware:
                    self._make_aware(agent)
                    self.first_heard[agent_id] = (round_index, teller_id)
                    self.from_people += 1

        rng = self._rng("purchases", round_index)
        draws = rng.random(len(agents))
        # Intent is the chance of buying within INTENT_HORIZON_DAYS of hearing about
        # the product, so a round carries the share of it that its days cover.
        share_of_horizon = self.config.window_days / INTENT_HORIZON_DAYS / self.rounds
        for agent, draw in zip(agents, draws, strict=True):
            state = agent.state
            if not state.aware or state.adopted:
                continue
            intent = min(0.995, state.purchase_intent)
            chance = 1.0 - (1.0 - intent) ** share_of_horizon
            self.expected_buyers += chance
            if draw < chance:
                self._buy(agent, round_index, rng)
        if self.config.monthly:
            self._cancel(agents, round_index)

    def _cancel(self, agents: list[ConsumerAgent], round_index: int) -> None:
        rng = self._rng("cancellations", round_index)
        months = self.config.window_days / 30.0 / self.rounds
        for agent, draw in zip(agents, rng.random(len(agents)), strict=True):
            state = agent.state
            if not state.adopted or state.cancelled or state.adopted_round == round_index:
                continue
            unhappy = max(0.0, -(state.satisfaction or 0.0))
            monthly = min(0.9, MONTHLY_CANCEL_BASE + MONTHLY_CANCEL_UNHAPPY * unhappy)
            if draw < 1.0 - (1.0 - monthly) ** months:
                state.cancelled = True
                self.cancelled += 1

    def _buy(self, agent: ConsumerAgent, round_index: int, rng: np.random.Generator) -> None:
        state = agent.state
        satisfaction = self._experience(agent, rng)
        state.adopted = True
        state.adopted_round = round_index
        state.satisfaction = satisfaction
        for topic, share in (("quality", 0.7), ("usefulness", 0.6), ("trust", 0.6)):
            current = getattr(state.beliefs, topic)
            setattr(
                state.beliefs, topic, clamp_opinion((1 - share) * current + share * satisfaction)
            )
        state.confidence = max(state.confidence, 0.85)
        state.knowledge = max(state.knowledge, 0.80)
        state.product_salience = clamp01(0.70 + 0.25 * abs(satisfaction))
        # People with a strong experience are likelier to write about it.
        if rng.random() < self.config.review_rate * (0.5 + 1.2 * abs(satisfaction)):
            self.reviews.append(satisfaction)

    def _experience(self, agent: ConsumerAgent, rng: np.random.Generator) -> float:
        profile = self.profile
        product = (
            0.25
            + 0.45 * profile.quality_evidence
            + 0.25 * profile.usefulness_evidence
            + 0.10 * profile.support_reliability
            - 0.55 * profile.reliability_risk
            - 0.45 * profile.safety_risk
            - 0.20 * profile.claim_uncertainty
        )
        fit = 0.25 * agent.state.beliefs.usefulness
        return clamp_opinion(product + fit + float(rng.normal(0.0, 0.28)))

    def summary(self, agents: list[ConsumerAgent]) -> MarketSummary:
        heard: Counter[int] = Counter()
        for known in self.known.values():
            heard.update(known)
        return MarketSummary(
            window_days=self.config.window_days,
            aware_count=sum(agent.state.aware for agent in agents),
            buyer_count=sum(agent.state.adopted for agent in agents),
            aware_from_advertising=self.from_advertising,
            aware_from_people=self.from_people,
            review_count=len(self.reviews),
            average_review_stars=(
                3.0 + 2.0 * float(np.mean(self.reviews)) if self.reviews else None
            ),
            claims=tuple(
                sorted(
                    (
                        ClaimSpread(claim, heard[index], self.repeats[index])
                        for index, claim in enumerate(self.claims)
                    ),
                    key=lambda item: (-item.times_repeated, item.claim.text),
                )
            ),
            expected_buyers=self.expected_buyers,
            cancelled_count=self.cancelled,
            first_heard=dict(self.first_heard),
        )

    def _rng(self, *parts: object) -> np.random.Generator:
        text = ":".join(str(part) for part in (self.seed, "market", *parts))
        digest = hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()
        return np.random.default_rng(int.from_bytes(digest, "big"))


def _reachability(agent: ConsumerAgent) -> float:
    return (
        0.45
        + 0.55 * agent.context.technology.digital_comfort
        + 0.55 * agent.context.social.influencer_susceptibility
    )


_CLAIM_LINES: dict[str, tuple[str, ...]] = {
    "heard_positive": (
        "What I like is {claim}.",
        "For me {claim} is a real plus.",
        "I would give it a point for {claim}.",
        "If {claim} is true, that is worth something.",
    ),
    "heard_negative": (
        "What bothers me is {claim}.",
        "I keep coming back to {claim}.",
        "Think about {claim} before you spend on it.",
        "I am not comfortable with {claim}.",
    ),
    "used_positive": (
        "I bought it, and I am happy with {claim}.",
        "I have been using it. No complaints about {claim}.",
    ),
    "used_negative": (
        "I bought it and I regret it, mostly because of {claim}.",
        "I have it at home, and {claim} is a real problem.",
    ),
}

_PLAIN_LINES: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "price": (
        ("It costs too much for what it is.", "I would not pay that much for it."),
        ("The price is about what I would expect.", "I am not sure about the price either way."),
        ("The price seems fair to me.", "For that money, it is not a bad deal."),
    ),
    "usefulness": (
        ("I just do not see myself using it.", "It does not solve a problem I have."),
        ("It might be handy now and then.", "I could use it, but I manage without it."),
        ("I would use something like this a lot.", "It would make my week easier."),
    ),
    "quality": (
        ("I doubt it will last.", "It does not sound well made."),
        ("I cannot tell how good it is until I see one.", "It looks average to me."),
        ("It sounds properly made.", "I think it would hold up."),
    ),
    "trust": (
        ("I do not really believe what they say.", "I would want proof first."),
        ("I would ask someone who has used it.", "I do not know enough about the company."),
        ("I think they will stand behind it.", "It feels like an honest offer."),
    ),
    "novelty": (
        ("There is nothing new here.", "I have seen the same thing before."),
        ("It is a little different, that is all.", "New or not, it has to work."),
        ("I have not seen one like this.", "It is a fresh idea."),
    ),
    "privacy": (
        ("I do not like how much it would know about me.", "I would worry about my data."),
        ("I would check what data it keeps.", "I have not thought about the data side."),
        ("I am fine with the data side of it.", "Nothing about my data worries me here."),
    ),
}


def _choose(options: tuple[str, ...], said: set[str], rng: np.random.Generator) -> str:
    """One option at random, moving past lines this conversation already used."""
    start = int(rng.integers(0, len(options)))
    ordered = options[start:] + options[:start]
    return next((option for option in ordered if option not in said), ordered[0])


def _claim_line(
    stance: float, speaker: ConsumerAgent, said: set[str], rng: np.random.Generator
) -> str:
    tone = "positive" if stance >= 0 else "negative"
    options = _CLAIM_LINES[f"{'used' if speaker.state.adopted else 'heard'}_{tone}"]
    return _choose(options, said, rng)


def _plain_line(topic: str, stance: float, said: set[str], rng: np.random.Generator) -> str:
    options = _PLAIN_LINES[topic][0 if stance < -0.12 else 2 if stance > 0.12 else 1]
    return _choose(options, said, rng)


def _decision_text(speaker: ConsumerAgent, rng: np.random.Generator) -> str:
    state = speaker.state
    if state.cancelled:
        return "I have cancelled it."
    if state.adopted:
        good = (state.satisfaction or 0.0) >= 0
        return "I would buy it again." if good else "I would not buy it again."
    if state.purchase_intent >= 0.45:
        options = ("I will probably get one.", "I think I am going to try it.")
    elif state.purchase_intent >= 0.18:
        options = ("I might try it, not right now though.", "Let me think about it.")
    else:
        options = ("I will pass.", "It is not for me.", "I am not going to buy it.")
    return options[int(rng.integers(0, len(options)))]
