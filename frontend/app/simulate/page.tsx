import type { Metadata } from "next";

import { SetupForm } from "@/features/setup/setup-form";

export const metadata: Metadata = { title: "New simulation | ModelCouncil" };

export default function SimulatePage() {
  return (
    <div className="page">
      <header className="pageIntro">
        <h1>Put your product in front of people</h1>
        <p>Describe it, choose who sees it, and watch simulated people hear about it, talk and decide.</p>
      </header>
      <SetupForm />
    </div>
  );
}
