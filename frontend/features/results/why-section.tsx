import { reasonLabel } from "@/lib/labels";
import { sharePercent } from "@/lib/launch-format";
import type { ProductClaim, ReasonGroup } from "@/types/results";

export function WhySection({ reasons, claims }: { reasons: ReasonGroup[]; claims: ProductClaim[] }) {
  if (!reasons.length && !claims.length) return null;
  const top = Math.max(0.01, ...claims.map((claim) => claim.heard_share));
  return (
    <section className="panel" id="why" aria-labelledby="why-title">
      <div className="sectionTop">
        <div>
          <h2 id="why-title">What decides it</h2>
          <p>The main reason behind each person&apos;s first reaction. The quotes are from simulated people.</p>
        </div>
      </div>
      {reasons.length ? (
        <div className="reasonGrid">
          {reasons.slice(0, 6).map((reason) => (
            <article key={`${reason.driver}-${reason.leaning}`} className={reason.leaning === "for" ? "reason reasonFor" : "reason"}>
              <h3><strong>{sharePercent(reason.share)}</strong>{reasonLabel(reason)}</h3>
              {reason.quotes.slice(0, 2).map((quote) => <blockquote key={quote}>“{quote}”</blockquote>)}
            </article>
          ))}
        </div>
      ) : null}
      {claims.length ? (
        <div className="subSection">
          <h3>What people repeat to each other</h3>
          <ul className="claimRows">
            {claims.slice(0, 8).map((claim) => (
              <li key={claim.text}>
                <span>
                  {claim.text}
                  <small>
                    {claim.valence >= 0 ? "Speaks for it" : "Speaks against it"}
                    {claim.stated ? ", from your pitch" : ", a likely doubt, not from your pitch"}
                  </small>
                </span>
                <i aria-hidden="true"><b data-against={claim.valence < 0 || undefined} style={{ width: `${(claim.heard_share / top) * 100}%` }} /></i>
                <strong>{sharePercent(claim.heard_share)}</strong>
                <small>
                  {claim.times_repeated > 0
                    ? `repeated ${claim.times_repeated.toLocaleString("en-US")} ${claim.times_repeated === 1 ? "time" : "times"}`
                    : "nobody brought it up"}
                </small>
              </li>
            ))}
          </ul>
          <p className="hint">The bar is the share of people who heard the point.</p>
        </div>
      ) : null}
    </section>
  );
}
