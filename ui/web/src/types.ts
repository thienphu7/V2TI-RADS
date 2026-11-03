export type Fact = { value: string | null; source: string; evidence: string };
export type Proposal = { path: string; value: string; evidence: string };
export type Snapshot = {
  session_id: string;
  case_id: string;
  revision: number;
  sequence: number;
  status: "idle" | "recording" | "paused" | "stopped" | "finished" | "error";
  scenario: string;
  benchmark_id: string | null;
  pid: string;
  template: string;
  saved_revision: number | null;
  fields: Record<string, Fact>;
  proposals: Record<string, Proposal>;
  transcript: string;
  extraction_stale: boolean;
  validation_revision: number | null;
  reviewed_revision: number | null;
  warnings: string[];
  error: string;
  notice: string;
  assessments: Record<string, string | null>;
  samples: { id: string; text: string }[];
  completed: string[];
  reference: string;
  pending: string[];
  text: string;
  json: string;
};
export type Config = {
  labels: Record<string, string>;
  features: string[];
  templates: string[];
  scenarios: Record<string, string>;
  benchmarks: { id: string; category: string }[];
};
export type Command = {
  kind:
    | "event"
    | "edit"
    | "identity"
    | "template"
    | "transcript"
    | "validate"
    | "review"
    | "resolve"
    | "retry"
    | "complete";
  path?: string;
  value?: string;
  sequence?: number;
  status?: string;
  completed?: string[];
  accept?: boolean;
};
export type Send = (command: Command) => Promise<Snapshot | null>;
export type Archived = {
  key: string;
  case_id: string;
  revision: string;
  created_at: string;
  time: string;
  patient: string;
  physician: string;
  pid?: string;
  text: string;
  json: string;
  note: string;
  deleted: string;
};
