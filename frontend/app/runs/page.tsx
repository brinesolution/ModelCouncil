import type { Metadata } from "next";

import { RunsBoard } from "@/features/runs/runs-board";

export const metadata: Metadata = { title: "Runs | ModelCouncil" };

export default function RunsPage() {
  return <div className="page"><RunsBoard /></div>;
}
