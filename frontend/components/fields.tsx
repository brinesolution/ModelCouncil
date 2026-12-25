"use client";

import { useId, type ReactNode } from "react";

/** One choice out of a few, shown as a row of joined buttons. */
export function Choice<T extends string>({
  legend,
  value,
  options,
  onChange,
  hint,
  disabled = false,
}: {
  legend: string;
  value: T;
  options: readonly { key: T; label: string; note?: string }[];
  onChange: (next: T) => void;
  hint?: ReactNode;
  disabled?: boolean;
}) {
  const name = useId();
  return (
    <fieldset className="choice" disabled={disabled}>
      <legend>{legend}</legend>
      <div className="choiceRow">
        {options.map((option) => (
          <label key={option.key}>
            <input
              type="radio"
              name={name}
              value={option.key}
              checked={value === option.key}
              onChange={() => onChange(option.key)}
            />
            <span>
              {option.label}
              {option.note ? <small>{option.note}</small> : null}
            </span>
          </label>
        ))}
      </div>
      {hint ? <p className="hint">{hint}</p> : null}
    </fieldset>
  );
}

/** Any number of choices. None ticked means everybody. */
export function Chips<T extends string | number>({
  legend,
  values,
  options,
  onChange,
}: {
  legend: string;
  values: T[];
  options: readonly { key: T; label: string }[];
  onChange: (next: T[]) => void;
}) {
  return (
    <fieldset className="chips">
      <legend>{legend}{values.length ? null : <small>Everybody</small>}</legend>
      <div>
        {options.map((option) => (
          <label key={option.key}>
            <input
              type="checkbox"
              checked={values.includes(option.key)}
              onChange={(event) => {
                const next = event.target.checked
                  ? [...values, option.key]
                  : values.filter((item) => item !== option.key);
                // Everything ticked is the same as nothing ticked.
                onChange(next.length === options.length ? [] : next);
              }}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Field({
  label,
  hint,
  error,
  wide = false,
  children,
}: {
  label: string;
  hint?: ReactNode;
  error?: string | null;
  wide?: boolean;
  /** Receives the ids that tie the control to its label and its notes. */
  children: (ids: { id: string; "aria-describedby": string | undefined; "aria-invalid": boolean }) => ReactNode;
}) {
  const id = useId();
  return (
    <div className={wide ? "field fieldWide" : "field"}>
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": hint || error ? `${id}-note` : undefined, "aria-invalid": Boolean(error) })}
      {hint || error ? <p id={`${id}-note`} className={error ? "fieldError" : "hint"}>{error ?? hint}</p> : null}
    </div>
  );
}

export function Tick({
  label,
  hint,
  checked,
  onChange,
  disabled = false,
}: {
  label: string;
  hint?: ReactNode;
  checked: boolean;
  onChange: (next: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="tick">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
      <span>
        <strong>{label}</strong>
        {hint ? <small>{hint}</small> : null}
      </span>
    </label>
  );
}
