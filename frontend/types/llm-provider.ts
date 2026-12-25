export type LlmProviderKind = "cloud" | "local";

export interface LlmModelDescriptor {
  id: string;
  label: string;
  size_bytes: number | null;
  parameter_size: string | null;
  quantization: string | null;
  recommended: boolean;
}

export interface LlmProviderDescriptor {
  id: string;
  label: string;
  kind: LlmProviderKind;
  available: boolean;
  reachable: boolean;
  status_message: string;
  models: LlmModelDescriptor[];
  /** What is left on a paid account, when the service says. */
  credit_usd: number | null;
}

export interface LlmProviderCatalog {
  providers: LlmProviderDescriptor[];
}
