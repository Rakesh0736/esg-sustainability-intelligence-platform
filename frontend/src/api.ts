export interface AgentSpec {
  name: string;
  display_name: string;
  stage_order: number;
  description: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  tools: string[];
  status: string;
  total_runs: number;
  total_failures: number;
  avg_latency_ms: number;
  last_error?: string | null;
}

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  company: string;
  period: string;
  facility: string;
  source_tier: string;
  extraction_status: string;
  metrics_count: number;
  chunks_count: number;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface QuestionnaireItem {
  id: string;
  name: string;
  framework: string;
  company: string;
  period: string;
  total_questions: number;
  column_mapping: Record<string, string>;
  created_at: string;
}

export interface WorkflowSummary {
  id: string;
  title: string;
  company: string;
  period: string;
  frameworks: string[];
  status: string;
  current_agent?: string | null;
  last_completed_agent?: string | null;
  error_message?: string | null;
  total_tokens: number;
  total_cost_usd: number;
  total_latency_ms: number;
  created_at: string;
  completed_at?: string | null;
}

export interface ExecutionRecord {
  id: string;
  agent_name: string;
  attempt: number;
  status: string;
  mode: string;
  output_summary: Record<string, unknown>;
  tool_calls: Array<Record<string, unknown>>;
  logs: string[];
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_ms: number;
  retries: number;
  error_message?: string | null;
  started_at: string;
  finished_at?: string | null;
}

export interface CalculationItem {
  id: string;
  metric_key: string;
  scope: string;
  formula: string;
  inputs: Array<Record<string, unknown>>;
  emission_factor_id: string;
  emission_factor_version: string;
  emission_factor_source: string;
  result_value: number;
  result_unit: string;
  calculation_steps: string[];
}

export interface ComplianceItem {
  id: string;
  framework: string;
  requirement_code: string;
  title: string;
  pillar: string;
  applicable: boolean;
  material: boolean;
  status: string;
  finding_detail: string;
  missing_metrics: string[];
  evidence_refs: string[];
}

export interface ConflictCandidate {
  source_label: string;
  page_or_cell_ref: string;
  raw_value: number;
  raw_unit: string;
  comparable_value: number;
  comparable_unit: string;
  year: string;
  facility: string;
  boundary: string;
  is_estimated: boolean;
  is_hidden_sheet: boolean;
  source_tier: string;
}

export interface ConflictItem {
  id: string;
  metric_key: string;
  conflict_type: string;
  severity: string;
  description: string;
  candidates: ConflictCandidate[];
  status: string;
  resolved_value?: string | null;
  resolved_unit?: string | null;
  resolution_notes?: string | null;
  resolved_by?: string | null;
}

export interface AnswerRow {
  id: string;
  question_id: string;
  row_index: number;
  external_code: string;
  question_text: string;
  category: string;
  framework_ref: string;
  mapped_metric_key?: string | null;
  answer_value: string;
  unit: string;
  confidence: number;
  status: string;
  compliance_status: string;
  evidence_refs: string[];
  calculation_id?: string | null;
  conflict_id?: string | null;
  agent_task_id?: string | null;
  rationale: string;
}

export interface WorkflowDetail {
  workflow: WorkflowSummary & {
    objective: string;
    report_markdown?: string | null;
    report_json?: Record<string, unknown> | null;
    checkpoint_state?: Record<string, unknown>;
  };
  executions: ExecutionRecord[];
  calculations: CalculationItem[];
  compliance_findings: ComplianceItem[];
  conflicts: ConflictItem[];
  web_sources: Array<Record<string, unknown>>;
  approvals: Array<Record<string, unknown>>;
  audit_logs: Array<Record<string, unknown>>;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "esg_lead" | "analyst" | "auditor";
  permissions: string[];
  job_title: string;
  department: string;
  organization: string;
  theme_preference: "light" | "dark";
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

const TOKEN_STORAGE_KEY = "esg_auth_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options?.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(url, { ...options, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || JSON.stringify(data);
    } catch {
      msg = (await res.text()) || msg;
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  login: (email: string, password: string) =>
    req<AuthResponse>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    job_title?: string;
    department?: string;
    organization?: string;
  }) =>
    req<AuthResponse>("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getMe: () => req<UserProfile>("/api/auth/me"),
  updateProfile: (payload: Record<string, unknown>) =>
    req<UserProfile>("/api/auth/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listUsers: () => req<UserProfile[]>("/api/auth/users"),
  updateUserRole: (userId: string, payload: { role: string; is_active?: boolean }) =>
    req<UserProfile>(`/api/auth/users/${userId}/role`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  health: () => req<Record<string, unknown>>("/api/health"),
  listAgents: () => req<AgentSpec[]>("/api/agents"),
  listDocuments: () => req<DocumentItem[]>("/api/documents"),
  getDocMetrics: (id: string) => req<Array<Record<string, unknown>>>(`/api/documents/${id}/metrics`),
  extractDocument: (id: string) => req<Record<string, unknown>>(`/api/documents/${id}/extract`, { method: "POST" }),
  uploadDocument: (fd: FormData) => req<DocumentItem>("/api/documents/upload", { method: "POST", body: fd }),
  listQuestionnaires: () => req<QuestionnaireItem[]>("/api/questionnaires"),
  uploadQuestionnaire: (fd: FormData) => req<QuestionnaireItem>("/api/questionnaires/upload", { method: "POST", body: fd }),
  loadSampleDataset: () => req<{ document_ids: string[]; questionnaires: QuestionnaireItem[] }>("/api/demo/load-sample-dataset", { method: "POST" }),
  listWorkflows: () => req<WorkflowSummary[]>("/api/workflows"),
  createWorkflow: (payload: Record<string, unknown>) =>
    req<{ id: string; status: string; title: string }>("/api/workflows", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  resumeWorkflow: (id: string) =>
    req<{ id: string; status: string; resume_from_agent: string }>(`/api/workflows/${id}/resume`, { method: "POST" }),
  getWorkflowDetail: (id: string) => req<WorkflowDetail>(`/api/workflows/${id}`),
  getWorkflowAnswers: (id: string, params: { status?: string; search?: string; limit?: number; offset?: number }) => {
    const sp = new URLSearchParams();
    if (params.status) sp.set("status", params.status);
    if (params.search) sp.set("search", params.search);
    sp.set("limit", String(params.limit ?? 100));
    sp.set("offset", String(params.offset ?? 0));
    return req<{ total: number; items: AnswerRow[] }>(`/api/workflows/${id}/answers?${sp.toString()}`);
  },
  getAnswerLineage: (id: string) => req<Record<string, unknown>>(`/api/answers/${id}/lineage`),
  resolveConflict: (id: string, payload: Record<string, unknown>) =>
    req<Record<string, unknown>>(`/api/conflicts/${id}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  approveAnswer: (id: string, payload: Record<string, unknown>) =>
    req<Record<string, unknown>>(`/api/answers/${id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listEmissionFactors: () => req<{ version: string; factors: Array<Record<string, unknown>> }>("/api/emission-factors"),
  getBenchmark: () => req<Record<string, unknown>>("/api/benchmarks/latest"),
};
