"use client";

import { Field } from "@/components/fields";
import { PRODUCT_PRESETS, getProductPreset } from "@/lib/product-presets";
import { productFields, type RunSettings } from "@/lib/run-settings";
import type { BillingCadence } from "@/types/simulation";

export type SettingsProps = {
  settings: RunSettings;
  change: (next: Partial<RunSettings>) => void;
  /** The error to show beside a field, when that field is what stops the run. */
  errorFor: (field: keyof RunSettings) => string | null;
};

const LONGEST_PITCH = 12_000;

export function ProductSection({ settings, change, errorFor }: SettingsProps) {
  const edit = (next: Partial<RunSettings>) => change({ ...next, presetId: "custom" });
  const preset = getProductPreset(settings.presetId);

  return (
    <section className="setupSection" aria-labelledby="product-title">
      <div className="sectionTop">
        <div>
          <h2 id="product-title">Your product</h2>
          <p>Write what a customer would read, faults included. The people react to what you write here.</p>
        </div>
      </div>

      <div className="fieldGrid">
        <Field label="Start from" hint={preset ? preset.summary : "Your own product. Pick an example to replace it."} wide>
          {(ids) => (
            <select
              {...ids}
              value={settings.presetId}
              onChange={(event) =>
                change(event.target.value === "custom" ? { presetId: "custom" } : productFields(event.target.value))
              }
            >
              <option value="custom">My own product</option>
              {PRODUCT_PRESETS.map((item) => (
                <option key={item.id} value={item.id}>Example: {item.name}</option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Name" error={errorFor("name")}>
          {(ids) => <input {...ids} name="product-name" maxLength={120} value={settings.name} onChange={(event) => edit({ name: event.target.value })} />}
        </Field>
        <Field label="Category" hint="For example: kitchen appliance">
          {(ids) => <input {...ids} name="category" maxLength={120} value={settings.category} onChange={(event) => edit({ category: event.target.value })} />}
        </Field>
        <Field label="Price in rupees" hint="Leave empty if there is no price yet." error={errorFor("price")}>
          {(ids) => <input {...ids} name="price" inputMode="decimal" value={settings.price} onChange={(event) => edit({ price: event.target.value })} />}
        </Field>
        <Field label="Paid">
          {(ids) => (
            <select {...ids} name="billing" value={settings.billing} onChange={(event) => edit({ billing: event.target.value as BillingCadence })}>
              <option value="auto">Work it out from the pitch</option>
              <option value="one_time">Once</option>
              <option value="monthly">Every month</option>
              <option value="yearly">Every year</option>
            </select>
          )}
        </Field>
        <Field
          label="Pitch"
          error={errorFor("pitch")}
          hint={`${settings.pitch.length.toLocaleString("en-US")} of ${LONGEST_PITCH.toLocaleString("en-US")} characters`}
          wide
        >
          {(ids) => (
            <textarea {...ids} name="pitch" rows={8} maxLength={LONGEST_PITCH} value={settings.pitch} onChange={(event) => edit({ pitch: event.target.value })} />
          )}
        </Field>
        <Field label="Main rival" hint="Optional. People weigh your product against it." error={errorFor("rivalName")}>
          {(ids) => <input {...ids} name="rival-name" maxLength={120} placeholder="Name of the product" value={settings.rivalName} onChange={(event) => change({ rivalName: event.target.value })} />}
        </Field>
        <Field label="Rival's price in rupees" error={errorFor("rivalPrice")}>
          {(ids) => <input {...ids} name="rival-price" inputMode="decimal" value={settings.rivalPrice} onChange={(event) => change({ rivalPrice: event.target.value })} />}
        </Field>
      </div>
    </section>
  );
}
