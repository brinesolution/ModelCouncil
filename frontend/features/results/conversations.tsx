"use client";

import { useState } from "react";

import { rupees } from "@/lib/launch-format";
import type { SimulationAgentProfile, SimulationAgentTraits, SimulationConversation } from "@/types/results";

const TRAITS: ReadonlyArray<[keyof SimulationAgentTraits, string]> = [
  ["sociability", "Outgoing"],
  ["price_sensitivity", "Careful with money"],
  ["technology_adoption", "Quick to try new things"],
  ["emotionality", "Led by feelings"],
  ["logicality", "Led by facts"],
  ["stubbornness", "Hard to convince"],
  ["influence_power", "Convincing to others"],
  ["risk_tolerance", "Takes risks"],
  ["brand_loyalty", "Loyal to brands"],
];

function who(profile: SimulationAgentProfile): string {
  return `${profile.occupation}, ${profile.age}`;
}

function Profile({ profile }: { profile: SimulationAgentProfile }) {
  const facts: [string, string][] = [];
  if (profile.monthly_income_inr) facts.push(["Earns a month", rupees(profile.monthly_income_inr)]);
  if (profile.household_spend_per_person_inr != null) {
    facts.push(["Household spends per person", rupees(profile.household_spend_per_person_inr)]);
  }
  facts.push(["Youngest child", profile.youngest_child_age == null ? "None" : profile.youngest_child_age === 0 ? "Under 1" : String(profile.youngest_child_age)]);
  if (profile.primary_language) facts.push(["Language", profile.primary_language]);
  return (
    <div className="talkProfile" id="talk-profile">
      <dl>{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <ul>
        {TRAITS.map(([key, label]) => (
          <li key={key}>
            <span>{label}</span>
            <i aria-hidden="true"><b style={{ width: `${Math.round(profile.traits[key] * 100)}%` }} /></i>
            <small>{Math.round(profile.traits[key] * 100)}</small>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Conversations({
  conversations,
  dayOf,
}: {
  conversations: SimulationConversation[];
  dayOf: (round: number) => number;
}) {
  // Conversations a model wrote out come first in the list, because they read best.
  const [openId, setOpenId] = useState(
    () => (conversations.find((item) => item.language_source !== "background") ?? conversations[0])?.conversation_id,
  );
  const [profileId, setProfileId] = useState<number | null>(null);
  const open = conversations.find((item) => item.conversation_id === openId) ?? conversations[0];
  const written = conversations.filter((item) => item.language_source !== "background").length;

  if (!open) {
    return (
      <section className="panel" id="talk">
        <h2>What people said</h2>
        <p className="hint">Nobody talked about the product in this run.</p>
      </section>
    );
  }

  const profiles = [open.agent_a_profile, open.agent_b_profile];
  const profile = profiles.find((item) => item.agent_id === profileId);

  return (
    <section className="panel" id="talk" aria-labelledby="talk-title">
      <div className="sectionTop">
        <div>
          <h2 id="talk-title">What people said</h2>
          <p>
            The {conversations.length.toLocaleString("en-US")} conversations that mattered most.{" "}
            {written ? `An AI wrote out ${written} of them, the rest follow a template.` : "They follow a template, because no AI wrote them out."} The wording never changes the numbers.
          </p>
        </div>
      </div>
      <div className="talkLayout">
        <ul className="talkList" aria-label="Conversations">
          {conversations.map((item) => (
            <li key={item.conversation_id}>
              <button
                type="button"
                aria-current={item === open}
                onClick={() => { setOpenId(item.conversation_id); setProfileId(null); }}
              >
                <small>Day {dayOf(item.round)}{item.language_source !== "background" ? ", written out" : ""}</small>
                <strong>{who(item.agent_a_profile)}</strong>
                <span>with {who(item.agent_b_profile)}</span>
              </button>
            </li>
          ))}
        </ul>
        <article className="talkThread" aria-live="polite">
          <header>
            {profiles.map((item) => (
              <button
                key={item.agent_id}
                type="button"
                aria-expanded={profileId === item.agent_id}
                aria-controls="talk-profile"
                onClick={() => setProfileId(profileId === item.agent_id ? null : item.agent_id)}
              >
                {who(item)}
                <small>{profileId === item.agent_id ? "Hide details" : "About them"}</small>
              </button>
            ))}
          </header>
          {profile ? <Profile profile={profile} /> : null}
          <ol>
            {open.transcript.map((message, index) => {
              const first = message.speaker_id === open.agent_a_id;
              return (
                <li key={index} className={first ? "bubble" : "bubble bubbleOther"}>
                  <span className="srOnly">{who(first ? open.agent_a_profile : open.agent_b_profile)} said: </span>
                  {message.text}
                </li>
              );
            })}
          </ol>
        </article>
      </div>
    </section>
  );
}
