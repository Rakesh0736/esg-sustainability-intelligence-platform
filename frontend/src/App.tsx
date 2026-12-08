import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Award,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  Download,
  FileSpreadsheet,
  FileText,
  GitBranch,
  Layers,
  Lock,
  LogOut,
  Menu,
  Moon,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  Upload,
  User,
  X,
  XCircle,
} from "lucide-react";
import {
  AgentSpec,
  AnswerRow,
  api,
  AuthResponse,
  DocumentItem,
  ExecutionRecord,
  getStoredToken,
  QuestionnaireItem,
  setStoredToken,
  UserProfile,
  WorkflowDetail,
  WorkflowSummary,
} from "./api";
import {
  AgentLatencyWaterfall,
  ComplianceSummaryCard,
  QuestionnaireCoverageChart,
  ScopeEmissionsChart,
} from "./components/ChartsAndKPIs";
import { LoginView } from "./components/LoginView";
import { MarkdownReportView } from "./components/MarkdownReportView";
import { PipelineStageTrack } from "./components/PipelineStageTrack";
import { ProfileView } from "./components/ProfileView";
import { EmptyState, SlideOverDrawer, StatCard, StatusBadge } from "./components/ui";

type TabId =
  | "workflow"
  | "documents"
  | "questionnaire"
  | "conflicts"
  | "compliance"
  | "observability"
  | "report"
  | "profile";

const ALL_FRAMEWORKS = ["BRSR", "GRI", "IFRS_S1_S2", "ESRS", "GHG_PROTOCOL"];
const PAGE_SIZE = 50;

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("esg_theme");
    return saved === "dark" ? "dark" : "light";
  });
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecking, setAuthChecking] = useState(true);

  const [tab, setTab] = useState<TabId>("workflow");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [agents, setAgents] = useState<AgentSpec[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [questionnaires, setQuestionnaires] = useState<QuestionnaireItem[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [selectedWfId, setSelectedWfId] = useState<string>("");
  const [wfDetail, setWfDetail] = useState<WorkflowDetail | null>(null);
  const [selectedAgentName, setSelectedAgentName] = useState<string | null>("orchestrator");

  const [answers, setAnswers] = useState<AnswerRow[]>([]);
  const [answersTotal, setAnswersTotal] = useState(0);
  const [answerPage, setAnswerPage] = useState(0);
  const [answerSearch, setAnswerSearch] = useState("");
  const [answerStatusFilter, setAnswerStatusFilter] = useState("");

  const [selectedDocMetrics, setSelectedDocMetrics] = useState<Array<Record<string, unknown>>>([]);
  const [selectedDocName, setSelectedDocName] = useState("");
  const [lineageData, setLineageData] = useState<Record<string, unknown> | null>(null);
  const [showRawLineage, setShowRawLineage] = useState(false);
  const [emissionFactors, setEmissionFactors] = useState<Array<Record<string, unknown>>>([]);
  const [benchmark, setBenchmark] = useState<Record<string, unknown> | null>(null);
  const [selectedAgentSchema, setSelectedAgentSchema] = useState<AgentSpec | null>(null);

  const [wfTitle, setWfTitle] = useState("FY2025 Enterprise ESG & BRSR Assurance");
  const [wfObjective, setWfObjective] = useState(
    "Extract metrics from uploaded PDFs, OCR scans, Excel workbooks & DOCX; compute Scope 1, 2 (location/market), 3 & intensity KPIs; detect conflicts; auto-fill questionnaire and evaluate BRSR/GRI/IFRS S2/ESRS compliance."
  );
  const [wfCompany, setWfCompany] = useState("Meridian GreenTech Ltd.");
  const [wfPeriod, setWfPeriod] = useState("2025");
  const [wfFrameworks, setWfFrameworks] = useState<string[]>(["BRSR", "GRI", "IFRS_S1_S2", "ESRS", "GHG_PROTOCOL"]);
  const [wfQnrId, setWfQnrId] = useState<string>("");
  const [injectFailureAgent, setInjectFailureAgent] = useState<string>("");
  const [busyMsg, setBusyMsg] = useState<string>("");
  const [toast, setToast] = useState<string>("");

  const [conflictInputs, setConflictInputs] = useState<
    Record<string, { value: string; unit: string; notes: string }>
  >({});

  const wsRef = useRef<WebSocket | null>(null);

  // Sync Tailwind dark class on <html>
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("esg_theme", theme);
  }, [theme]);

  const applyTheme = async (next: "light" | "dark") => {
    setTheme(next);
    if (user) {
      try {
        const updated = await api.updateProfile({ theme_preference: next });
        setUser(updated);
      } catch {
        // Ignore network transient on theme toggle
      }
    }
  };

  // Restore session from stored token
  useEffect(() => {
    const tok = getStoredToken();
    if (!tok) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe()
      .then((me) => {
        setUser(me);
        if (me.theme_preference === "dark" || me.theme_preference === "light") {
          setTheme(me.theme_preference);
        }
      })
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 4500);
  };

  const refreshAll = async (focusWfId?: string) => {
    try {
      const [ags, docs, qnrs, wfs, efs, bench] = await Promise.all([
        api.listAgents(),
        api.listDocuments(),
        api.listQuestionnaires(),
        api.listWorkflows(),
        api.listEmissionFactors(),
        api.getBenchmark(),
      ]);
      setAgents(ags);
      setDocuments(docs);
      setQuestionnaires(qnrs);
      setWorkflows(wfs);
      setEmissionFactors(efs.factors || []);
      setBenchmark(bench);

      if (!wfQnrId && qnrs.length > 0) {
        setWfQnrId(qnrs[0].id);
      }
      const targetId = focusWfId || selectedWfId || (wfs[0]?.id ?? "");
      if (targetId) {
        setSelectedWfId(targetId);
        const detail = await api.getWorkflowDetail(targetId);
        setWfDetail(detail);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const refreshAnswers = async (wfId: string, page = answerPage) => {
    if (!wfId) return;
    try {
      const res = await api.getWorkflowAnswers(wfId, {
        status: answerStatusFilter || undefined,
        search: answerSearch || undefined,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      });
      setAnswers(res.items);
      setAnswersTotal(res.total);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    if (user) {
      refreshAll();
    }
  }, [user?.id]);

  useEffect(() => {
    if (user && selectedWfId) {
      setAnswerPage(0);
      api.getWorkflowDetail(selectedWfId).then(setWfDetail).catch(console.error);
      refreshAnswers(selectedWfId, 0);
    }
  }, [selectedWfId, user?.id]);

  useEffect(() => {
    if (user && selectedWfId) {
      refreshAnswers(selectedWfId, answerPage);
    }
  }, [answerStatusFilter, answerSearch, answerPage]);

  useEffect(() => {
    if (!user) return;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = `${proto}://${window.location.host}/ws/events`;
    try {
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;
      ws.onmessage = () => {
        if (selectedWfId) {
          api.getWorkflowDetail(selectedWfId).then(setWfDetail).catch(() => {});
        }
        api.listWorkflows().then(setWorkflows).catch(() => {});
        api.listAgents().then(setAgents).catch(() => {});
      };
      return () => ws.close();
    } catch {
      return;
    }
  }, [selectedWfId, user?.id]);

  useEffect(() => {
    const isRunning = wfDetail?.workflow?.status === "RUNNING" || wfDetail?.workflow?.status === "PENDING";
    if (!user || !isRunning || !selectedWfId) return;
    const timer = setInterval(() => {
      api.getWorkflowDetail(selectedWfId).then(setWfDetail).catch(() => {});
      api.listWorkflows().then(setWorkflows).catch(() => {});
      api.listAgents().then(setAgents).catch(() => {});
      refreshAnswers(selectedWfId, answerPage);
    }, 1200);
    return () => clearInterval(timer);
  }, [wfDetail?.workflow?.status, selectedWfId, answerPage, user?.id]);

  const handleAuthenticated = (res: AuthResponse) => {
    setStoredToken(res.access_token);
    setUser(res.user);
    if (res.user.theme_preference === "dark" || res.user.theme_preference === "light") {
      setTheme(res.user.theme_preference);
    }
    setTab("workflow");
    notify(`Signed in as ${res.user.full_name} (${res.user.role})`);
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setTab("workflow");
  };

  const canRunWorkflow = Boolean(user?.permissions.includes("run_workflow"));
  const canApprove = Boolean(user?.permissions.includes("resolve_conflicts"));

  const handleLoadSample = async () => {
    if (!canRunWorkflow) {
      notify("Read-only auditor role cannot mutate workspace data.");
      return;
    }
    setBusyMsg("Loading multi-format ESG dataset...");
    try {
      const res = await api.loadSampleDataset();
      await refreshAll();
      if (res.questionnaires.length > 0) {
        setWfQnrId(res.questionnaires[0].id);
      }
      notify(`Loaded ${res.document_ids.length} ESG files & ${res.questionnaires.length} questionnaires.`);
    } catch (e: unknown) {
      notify(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusyMsg("");
    }
  };

  const handleLaunchWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canRunWorkflow) {
      notify("Your role does not have permission to launch workflows.");
      return;
    }
    setBusyMsg("Launching 12-agent ESG workflow...");
    try {
      const res = await api.createWorkflow({
        title: wfTitle,
        objective: wfObjective,
        company: wfCompany,
        period: wfPeriod,
        frameworks: wfFrameworks,
        questionnaire_id: wfQnrId || null,
        document_ids: documents.map((d) => d.id),
        inject_failure_agent: injectFailureAgent || null,
      });
      setSelectedWfId(res.id);
      await refreshAll(res.id);
      notify(`Workflow launched (${res.id.slice(0, 8)}...)`);
    } catch (err: unknown) {
      notify(`Launch failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusyMsg("");
    }
  };

  const handleResumeWorkflow = async () => {
    if (!selectedWfId || !canRunWorkflow) return;
    setBusyMsg("Resuming workflow from preserved checkpoint...");
    try {
      const res = await api.resumeWorkflow(selectedWfId);
      await refreshAll(selectedWfId);
      notify(`Resumed cleanly from '${res.resume_from_agent}'`);
    } catch (err: unknown) {
      notify(`Resume failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusyMsg("");
    }
  };

  const handleDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setBusyMsg(`Uploading ${files.length} document(s)...`);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("company", wfCompany);
        fd.append("period", wfPeriod);
        await api.uploadDocument(fd);
      }
      await refreshAll();
      notify(`Uploaded ${files.length} document(s)`);
    } catch (err: unknown) {
      notify(`Upload error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusyMsg("");
    }
  };

  const handleQnrUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusyMsg("Inferring questionnaire columns semantically...");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", file.name);
      fd.append("company", wfCompany);
      fd.append("period", wfPeriod);
      const qnr = await api.uploadQuestionnaire(fd);
      setWfQnrId(qnr.id);
      await refreshAll();
      notify(`Parsed ${qnr.total_questions} questions from ${qnr.name}`);
    } catch (err: unknown) {
      notify(`Questionnaire error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusyMsg("");
    }
  };

  const handleResolveConflict = async (conflictId: string, action: "RESOLVED" | "ESCALATED") => {
    const form = conflictInputs[conflictId];
    if (!form?.value || !form?.notes) {
      notify("Enter an authoritative value and audit justification first.");
      return;
    }
    try {
      await api.resolveConflict(conflictId, {
        resolved_value: form.value,
        resolved_unit: form.unit || "",
        resolution_notes: form.notes,
        actor: user?.full_name || "Sustainability Assurance Lead",
        action,
      });
      await refreshAll(selectedWfId);
      await refreshAnswers(selectedWfId, answerPage);
      notify(`Conflict ${action.toLowerCase()} and recorded in approval history`);
    } catch (err: unknown) {
      notify(`Error: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const execByAgent = useMemo(() => {
    const map: Record<string, ExecutionRecord> = {};
    for (const ex of wfDetail?.executions || []) {
      map[ex.agent_name] = ex;
    }
    return map;
  }, [wfDetail]);

  const openConflictsCount = useMemo(
    () => (wfDetail?.conflicts || []).filter((c) => c.status === "OPEN").length,
    [wfDetail]
  );

  if (authChecking) {
    return (
      <div className="min-h-screen bg-[#f4efe1] dark:bg-[#0b1612] flex items-center justify-center text-xs text-stone-600 dark:text-slate-300">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginView
        theme={theme}
        onToggleTheme={() => applyTheme(theme === "light" ? "dark" : "light")}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  const navGroups: Array<{
    group: string;
    items: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }>; badge?: string | number }>;
  }> = [
    {
      group: "Operations",
      items: [
        { id: "workflow", label: "Overview & Pipeline", icon: Activity },
        { id: "documents", label: "Document Hub", icon: FileText, badge: documents.length || undefined },
        { id: "questionnaire", label: "Questionnaire AI", icon: FileSpreadsheet, badge: answersTotal || undefined },
      ],
    },
    {
      group: "Assurance & Audit",
      items: [
        { id: "conflicts", label: "Conflict Queue", icon: AlertTriangle, badge: openConflictsCount || undefined },
        { id: "compliance", label: "GHG & Compliance", icon: ShieldCheck },
        { id: "report", label: "Audit Report", icon: Award },
      ],
    },
    {
      group: "Account & Platform",
      items: [
        { id: "observability", label: "Agent Telemetry", icon: Cpu },
        { id: "profile", label: "User Profile & Roles", icon: User },
      ],
    },
  ];

  const pageMeta: Record<TabId, { title: string; subtitle: string }> = {
    workflow: {
      title: "Executive ESG Dashboard & Pipeline",
      subtitle: "Orchestrate 12 autonomous LangGraph agents, monitor GHG analytics & recover from faults",
    },
    documents: {
      title: "Universal Document Extraction Hub",
      subtitle: "Ingest PDFs, OCR scans, multi-sheet Excel (merged/hidden/formulas), Word DOCX & CSV",
    },
    questionnaire: {
      title: "Questionnaire Intelligence",
      subtitle: "Column-independent semantic mapping with primary/secondary evidence citations & lineage",
    },
    conflicts: {
      title: "Conflict Escalation & Approvals",
      subtitle: "Human-in-the-loop resolution for period, boundary, unit & actual-vs-estimated mismatches",
    },
    compliance: {
      title: "Deterministic GHG & Compliance Engine",
      subtitle: "Scope 1, 2 (location & market), 3 calculations and BRSR / GRI / IFRS / ESRS posture",
    },
    observability: {
      title: "Agent Observability, Registry & Benchmarks",
      subtitle: "Per-agent latency waterfall, cost/token telemetry, I/O schemas & ground-truth scores",
    },
    report: {
      title: "Executive ESG Assurance Report",
      subtitle: "Audit-ready disclosure narrative with complete metric provenance and compliance matrix",
    },
    profile: {
      title: "User Profile, Theme & Role Access",
      subtitle: "Manage personal details, Light/Dark theme preferences, and role-based permissions",
    },
  };

  const totalPages = Math.max(1, Math.ceil(answersTotal / PAGE_SIZE));
  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-screen bg-[#f4efe1] dark:bg-[#0b1612] text-stone-900 dark:text-[#e8f1ec] flex">
      {/* Deep Forest Green Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#143326] dark:bg-[#08130e] text-[#f4efe1] border-r border-[#0e261c] dark:border-[#183026] flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="px-4 py-4 border-b border-white/10 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#f4efe1]/15 border border-[#f4efe1]/25 flex items-center justify-center">
              <GitBranch className="w-4 h-4 text-[#d8eadf]" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wider text-[#f4efe1]">ESG</div>
              <div className="text-[10px] text-[#cbe2d4]/75">Sustainability Intelligence</div>
            </div>
          </div>
          <button onClick={() => setMobileNavOpen(false)} className="lg:hidden text-[#cbe2d4] hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Active Workflow Switcher */}
        <div className="p-3 border-b border-white/10 space-y-2">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#cbe2d4]/70">Active Workflow</div>
          <select
            value={selectedWfId}
            onChange={(e) => setSelectedWfId(e.target.value)}
            className="w-full bg-[#0e261c] dark:bg-[#0d1d17] border border-white/15 rounded-lg px-2.5 py-1.5 text-xs text-[#f4efe1] focus:outline-none focus:border-[#8ec5a6]"
          >
            {workflows.length === 0 && <option value="">No workflows yet</option>}
            {workflows.map((w) => (
              <option key={w.id} value={w.id}>
                {w.title.slice(0, 34)} ({w.status})
              </option>
            ))}
          </select>
          {canRunWorkflow && (
            <button
              onClick={handleLoadSample}
              className="w-full py-1.5 px-2.5 rounded-lg bg-[#f4efe1] text-[#143326] hover:bg-[#efe8d8] text-xs font-bold flex items-center justify-center gap-1.5 transition shadow-sm"
            >
              <Database className="w-3.5 h-3.5" /> Load Sample ESG Data
            </button>
          )}
        </div>

        {/* Navigation Groups */}
        <nav className="flex-1 overflow-y-auto p-3 space-y-5">
          {navGroups.map((grp) => (
            <div key={grp.group} className="space-y-1">
              <div className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-[#cbe2d4]/55">
                {grp.group}
              </div>
              {grp.items.map((item) => {
                const Icon = item.icon;
                const active = tab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setTab(item.id);
                      setMobileNavOpen(false);
                    }}
                    className={`w-full px-2.5 py-2 rounded-lg text-xs font-medium flex items-center justify-between transition ${
                      active
                        ? "bg-[#f4efe1]/15 text-[#f4efe1] border border-[#f4efe1]/25 shadow-xs"
                        : "text-[#dfece4]/80 hover:text-white hover:bg-white/10 border border-transparent"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="w-4 h-4 shrink-0" />
                      {item.label}
                    </span>
                    {item.badge !== undefined && (
                      <span
                        className={`px-1.5 py-0.5 rounded-full text-[10px] font-mono ${
                          item.id === "conflicts" && Number(item.badge) > 0
                            ? "bg-[#e7b45c] text-stone-950 font-bold"
                            : "bg-white/15 text-[#f4efe1]"
                        }`}
                      >
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        {/* User Profile Card in Sidebar */}
        <div className="p-3 border-t border-white/10 space-y-2.5 bg-black/15">
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setTab("profile")}
              className="w-8 h-8 rounded-lg bg-[#f4efe1]/20 border border-[#f4efe1]/30 text-xs font-bold flex items-center justify-center shrink-0 hover:bg-[#f4efe1]/30 transition"
              title="Open Profile"
            >
              {initials}
            </button>
            <div className="min-w-0 flex-1">
              <button
                onClick={() => setTab("profile")}
                className="text-xs font-semibold text-white truncate block hover:underline text-left w-full"
              >
                {user.full_name}
              </button>
              <div className="text-[10px] font-mono uppercase text-emerald-300">{user.role}</div>
            </div>
            <button
              onClick={handleLogout}
              title="Sign Out"
              className="p-1.5 rounded-lg text-[#cbe2d4] hover:text-white hover:bg-white/10 transition"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="text-[10px] text-[#cbe2d4]/70 flex items-center justify-between pt-1 border-t border-white/10">
            <span className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> 12 Agents Online
            </span>
            <span className="font-mono">EF v2025.1</span>
          </div>
        </div>
      </aside>

      {/* Main Workspace */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Header */}
        <header className="sticky top-0 z-20 bg-[#fcf9f1]/95 dark:bg-[#0f1e18]/95 backdrop-blur border-b border-[#ddd4be] dark:border-[#213d31] px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden p-1.5 rounded-lg bg-[#f3efe6] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] text-stone-700 dark:text-slate-200"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-sm sm:text-base font-bold text-stone-900 dark:text-white truncate">{pageMeta[tab].title}</h1>
              <p className="text-xs text-stone-500 dark:text-slate-400 truncate">{pageMeta[tab].subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {wfDetail && (
              <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#ece4d0] dark:bg-[#13241d] border border-[#e2dac9] dark:border-[#213d31] text-xs">
                <span className="text-stone-900 dark:text-white font-semibold">{wfDetail.workflow.company}</span>
                <span className="text-stone-400">·</span>
                <span className="text-[#1b4d3e] dark:text-emerald-300 font-mono font-semibold">FY{wfDetail.workflow.period}</span>
                <StatusBadge label={wfDetail.workflow.status} />
              </div>
            )}

            <button
              onClick={() => applyTheme(theme === "light" ? "dark" : "light")}
              title={theme === "light" ? "Switch to Dark Theme" : "Switch to Light Cream Theme"}
              className="px-2.5 py-1.5 rounded-lg bg-[#fcf9f1] dark:bg-[#13241d] hover:bg-[#ece4d0] dark:hover:bg-[#1a3128] border border-[#ddd4be] dark:border-[#213d31] text-xs font-medium text-stone-700 dark:text-slate-200 flex items-center gap-1.5 transition shadow-xs"
            >
              {theme === "dark" ? <Sun className="w-3.5 h-3.5 text-amber-300" /> : <Moon className="w-3.5 h-3.5 text-[#1b4d3e]" />}
              <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>

            <button
              onClick={() => setTab("profile")}
              className="px-2.5 py-1.5 rounded-lg bg-[#edf5f0] dark:bg-emerald-950/60 border border-[#bdd8c8] dark:border-emerald-800 text-xs font-semibold text-[#1b4d3e] dark:text-emerald-300 flex items-center gap-1.5"
            >
              <User className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{user.role.toUpperCase()}</span>
            </button>

            <button
              onClick={() => refreshAll(selectedWfId)}
              className="px-3 py-1.5 rounded-lg bg-[#fcf9f1] dark:bg-[#13241d] hover:bg-[#ece4d0] dark:hover:bg-[#1a3128] border border-[#ddd4be] dark:border-[#213d31] text-xs font-medium text-stone-700 dark:text-slate-200 flex items-center gap-1.5 transition shadow-xs"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Floating Toast */}
        {(toast || busyMsg) && (
          <div className="fixed bottom-5 right-5 z-50 max-w-sm px-4 py-2.5 rounded-xl bg-[#143326] border border-[#2d6a4f] shadow-xl text-xs text-[#f4efe1] flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#8ec5a6] shrink-0" />
            <span>{busyMsg || toast}</span>
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto space-y-5">
          {/* TAB 1: WORKFLOW & PIPELINE */}
          {tab === "workflow" && (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
                <StatCard
                  label="Agents Completed"
                  value={`${(wfDetail?.executions || []).filter((e) => e.status === "COMPLETED").length} / 12`}
                  subtext={wfDetail ? `Total latency ${wfDetail.workflow.total_latency_ms.toFixed(0)} ms` : "Ready"}
                  icon={Cpu}
                  accent="forest"
                />
                <StatCard
                  label="Auto-Filled Items"
                  value={answersTotal}
                  subtext={questionnaires.length ? `${questionnaires.length} questionnaires loaded` : "No survey"}
                  icon={FileSpreadsheet}
                  accent="sage"
                />
                <StatCard
                  label="Open Conflicts"
                  value={openConflictsCount}
                  subtext={`${wfDetail?.conflicts.length || 0} total escalations`}
                  icon={AlertTriangle}
                  accent={openConflictsCount > 0 ? "orange" : "forest"}
                />
                <StatCard
                  label="LLM Tokens / Cost"
                  value={wfDetail ? wfDetail.workflow.total_tokens.toLocaleString() : 0}
                  subtext={wfDetail ? `$${wfDetail.workflow.total_cost_usd.toFixed(5)} USD` : "$0.00000 USD"}
                  icon={Layers}
                  accent="amber"
                />
              </div>

              {wfDetail?.workflow.status === "FAILED" && (
                <div className="bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="text-sm font-semibold text-rose-950 dark:text-rose-200 flex items-center gap-2">
                      <XCircle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                      Pipeline Interrupted at Agent: <code className="font-mono">{wfDetail.workflow.current_agent}</code>
                    </div>
                    <p className="text-xs text-rose-800 dark:text-rose-300">{wfDetail.workflow.error_message}</p>
                    <p className="text-[11px] text-stone-600 dark:text-slate-400">
                      State checkpoint safely persisted after{" "}
                      <code className="text-[#1b4d3e] dark:text-emerald-300 font-semibold">
                        {wfDetail.workflow.last_completed_agent || "start"}
                      </code>.
                    </p>
                  </div>
                  {canRunWorkflow && (
                    <button
                      onClick={handleResumeWorkflow}
                      className="px-4 py-2 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-[#f4efe1] text-xs font-semibold flex items-center gap-1.5 transition shadow-sm"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Resume from Checkpoint
                    </button>
                  )}
                </div>
              )}

              {wfDetail && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <ScopeEmissionsChart calculations={wfDetail.calculations} />
                  <ComplianceSummaryCard findings={wfDetail.compliance_findings} />
                </div>
              )}

              {answers.length > 0 && <QuestionnaireCoverageChart answers={answers} total={answersTotal} />}

              <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
                {/* Launch Panel */}
                <form
                  onSubmit={handleLaunchWorkflow}
                  className="xl:col-span-4 bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3 self-start"
                >
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-stone-900 dark:text-white flex items-center gap-2">
                      <Play className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400" /> Configure & Run Workflow
                    </h2>
                    <span className="text-[11px] font-medium text-stone-500 dark:text-slate-400">{documents.length} docs</span>
                  </div>

                  {!canRunWorkflow && (
                    <div className="p-2.5 rounded-lg bg-[#fbf5e3] dark:bg-amber-950/40 border border-[#e8d59e] dark:border-amber-800 text-[11px] text-[#7c5a10] dark:text-amber-200 flex items-center gap-1.5">
                      <Lock className="w-3.5 h-3.5 shrink-0" />
                      Read-only Auditor access: workflow execution disabled.
                    </div>
                  )}

                  <div>
                    <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Workflow Title</label>
                    <input
                      value={wfTitle}
                      onChange={(e) => setWfTitle(e.target.value)}
                      disabled={!canRunWorkflow}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e] focus:bg-white dark:focus:bg-[#0d1914]"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Company</label>
                      <input
                        value={wfCompany}
                        onChange={(e) => setWfCompany(e.target.value)}
                        disabled={!canRunWorkflow}
                        className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e]"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Reporting Period</label>
                      <input
                        value={wfPeriod}
                        onChange={(e) => setWfPeriod(e.target.value)}
                        disabled={!canRunWorkflow}
                        className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e]"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">ESG Research Objective</label>
                    <textarea
                      rows={3}
                      value={wfObjective}
                      onChange={(e) => setWfObjective(e.target.value)}
                      disabled={!canRunWorkflow}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e]"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Target Compliance Frameworks</label>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {ALL_FRAMEWORKS.map((fw) => {
                        const on = wfFrameworks.includes(fw);
                        return (
                          <button
                            type="button"
                            key={fw}
                            disabled={!canRunWorkflow}
                            onClick={() =>
                              setWfFrameworks((prev) =>
                                prev.includes(fw) ? prev.filter((x) => x !== fw) : [...prev, fw]
                              )
                            }
                            className={`px-2.5 py-1 rounded-md text-[11px] font-medium border transition ${
                              on
                                ? "bg-[#edf5f0] dark:bg-emerald-950 border-[#bdd8c8] dark:border-emerald-700 text-[#1b4d3e] dark:text-emerald-300"
                                : "bg-[#f4efe1] dark:bg-[#0d1914] border-[#ddd4be] dark:border-[#213d31] text-stone-500 dark:text-slate-400"
                            }`}
                          >
                            {fw}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Questionnaire Auto-Fill Target</label>
                    <select
                      value={wfQnrId}
                      onChange={(e) => setWfQnrId(e.target.value)}
                      disabled={!canRunWorkflow}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-2.5 py-1.5 text-xs text-stone-900 dark:text-white"
                    >
                      <option value="">-- None (Extraction & Compliance Only) --</option>
                      {questionnaires.map((q) => (
                        <option key={q.id} value={q.id}>
                          {q.name} ({q.total_questions} Qs)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">
                      Fault Injection (Test Checkpoint Recovery)
                    </label>
                    <select
                      value={injectFailureAgent}
                      onChange={(e) => setInjectFailureAgent(e.target.value)}
                      disabled={!canRunWorkflow}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-2.5 py-1.5 text-xs text-stone-900 dark:text-white"
                    >
                      <option value="">None — Standard Execution</option>
                      {agents.map((a) => (
                        <option key={a.name} value={a.name}>
                          Simulate fault at: {a.display_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button
                    type="submit"
                    disabled={!canRunWorkflow}
                    className="w-full py-2.5 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-[#f4efe1] text-xs font-semibold flex items-center justify-center gap-1.5 transition shadow-sm disabled:opacity-45"
                  >
                    <Play className="w-3.5 h-3.5" /> Run 12-Agent Pipeline
                  </button>
                </form>

                {/* 12-Agent Pipeline */}
                <div className="xl:col-span-8 space-y-5">
                  <PipelineStageTrack
                    agents={agents}
                    execByAgent={execByAgent}
                    selectedAgent={selectedAgentName}
                    onSelectAgent={setSelectedAgentName}
                  />
                </div>
              </div>
            </>
          )}

          {/* TAB 2: DOCUMENT HUB */}
          {tab === "documents" && (
            <div className="space-y-5">
              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">Ingested Evidence Sources</h2>
                  <p className="text-xs text-stone-500 dark:text-slate-400">
                    Supports digital & scanned PDFs (RapidOCR), multi-sheet Excel (merged cells, hidden sheets, formulas), DOCX & CSV
                  </p>
                </div>
                {canRunWorkflow && (
                  <div className="flex flex-wrap gap-2">
                    <label className="cursor-pointer px-3.5 py-2 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-[#f4efe1] text-xs font-semibold flex items-center gap-1.5 transition shadow-sm">
                      <Upload className="w-3.5 h-3.5" /> Upload Documents
                      <input type="file" multiple className="hidden" onChange={handleDocUpload} />
                    </label>
                    <label className="cursor-pointer px-3.5 py-2 rounded-lg bg-[#ece4d0] dark:bg-[#0d1914] hover:bg-[#e7decb] dark:hover:bg-[#1a3128] border border-[#d6ccb6] dark:border-[#244336] text-stone-800 dark:text-slate-200 text-xs font-semibold flex items-center gap-1.5 transition shadow-sm">
                      <FileSpreadsheet className="w-3.5 h-3.5" /> Upload Questionnaire
                      <input type="file" accept=".csv,.xlsx,.xlsm" className="hidden" onChange={handleQnrUpload} />
                    </label>
                  </div>
                )}
              </div>

              {documents.length === 0 ? (
                <EmptyState
                  icon={FileText}
                  title="No ESG Documents Uploaded"
                  description="Upload your company PDFs, spreadsheets, or Word files — or load the multi-format sample enterprise dataset."
                  action={
                    canRunWorkflow ? (
                      <button
                        onClick={handleLoadSample}
                        className="px-4 py-2 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] text-xs font-semibold text-[#f4efe1]"
                      >
                        Load Sample ESG Dataset
                      </button>
                    ) : undefined
                  }
                />
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {documents.map((d) => (
                    <div
                      key={d.id}
                      className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm flex flex-col justify-between gap-3 hover:border-[#9dc0ad] dark:hover:border-emerald-700 transition"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-sm font-semibold text-stone-900 dark:text-white truncate">{d.filename}</div>
                          <div className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
                            {d.file_type.toUpperCase()} · {(d.file_size_bytes / 1024).toFixed(1)} KB · {d.facility} · FY{d.period}
                          </div>
                        </div>
                        <StatusBadge label={d.extraction_status} />
                      </div>
                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        <span className="px-2 py-0.5 rounded bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] text-stone-700 dark:text-slate-300">
                          Metrics: <strong className="text-stone-900 dark:text-white">{d.metrics_count}</strong>
                        </span>
                        <span className="px-2 py-0.5 rounded bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] text-stone-700 dark:text-slate-300">
                          Chunks: <strong className="text-stone-900 dark:text-white">{d.chunks_count}</strong>
                        </span>
                        {Number(d.metadata?.ocr_pages_processed || 0) > 0 && (
                          <span className="px-2 py-0.5 rounded bg-[#fbf5e3] dark:bg-amber-950/60 border border-[#e8d59e] dark:border-amber-800 text-[#7c5a10] dark:text-amber-300">
                            RapidOCR Pages: {String(d.metadata.ocr_pages_processed)}
                          </span>
                        )}
                        {Number(d.metadata?.hidden_sheets_inspected || 0) > 0 && (
                          <span className="px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300">
                            Hidden Sheets: {String(d.metadata.hidden_sheets_inspected)}
                          </span>
                        )}
                        {Number(d.metadata?.formulas_detected || 0) > 0 && (
                          <span className="px-2 py-0.5 rounded bg-[#edf5f0] dark:bg-emerald-950/60 border border-[#bdd8c8] dark:border-emerald-800 text-[#1b4d3e] dark:text-emerald-300">
                            Excel Formulas: {String(d.metadata.formulas_detected)}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        <button
                          onClick={async () => {
                            setSelectedDocName(d.filename);
                            setSelectedDocMetrics(await api.getDocMetrics(d.id));
                          }}
                          className="text-xs font-semibold text-[#1b4d3e] dark:text-emerald-400 hover:underline transition"
                        >
                          Inspect Normalized Metrics & Cell/Page References →
                        </button>
                        {canRunWorkflow && d.metrics_count === 0 && (
                          <button
                            onClick={async () => {
                              setBusyMsg(`Extracting metrics from ${d.filename}...`);
                              try {
                                await api.extractDocument(d.id);
                                await refreshAll(selectedWfId);
                                setSelectedDocName(d.filename);
                                setSelectedDocMetrics(await api.getDocMetrics(d.id));
                                notify(`Extracted metrics from ${d.filename}`);
                              } catch (err: unknown) {
                                notify(`Extraction failed: ${err instanceof Error ? err.message : String(err)}`);
                              } finally {
                                setBusyMsg("");
                              }
                            }}
                            className="px-2.5 py-1 rounded-md bg-[#1b4d3e] hover:bg-[#143b2f] text-[#f4efe1] text-[11px] font-semibold"
                          >
                            Extract Now
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {selectedDocMetrics.length > 0 && (
                <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
                  <div className="px-4 py-3 border-b border-[#ddd4be] dark:border-[#213d31] flex items-center justify-between bg-[#ece4d0] dark:bg-[#0f1e18]">
                    <h3 className="text-sm font-semibold text-stone-900 dark:text-white">
                      Extracted Metrics — {selectedDocName} ({selectedDocMetrics.length})
                    </h3>
                    <button
                      onClick={() => setSelectedDocMetrics([])}
                      className="text-xs text-stone-500 dark:text-slate-400 hover:text-stone-900 dark:hover:text-white"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="overflow-x-auto max-h-96">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-[#f4efe1] dark:bg-[#0d1914] text-stone-600 dark:text-slate-400 border-b border-[#ddd4be] dark:border-[#213d31] sticky top-0">
                        <tr>
                          <th className="px-3 py-2.5 font-semibold">Metric Key</th>
                          <th className="px-3 py-2.5 font-semibold">Raw Value</th>
                          <th className="px-3 py-2.5 font-semibold">Normalized</th>
                          <th className="px-3 py-2.5 font-semibold">Year</th>
                          <th className="px-3 py-2.5 font-semibold">Facility</th>
                          <th className="px-3 py-2.5 font-semibold">Page / Cell Ref</th>
                          <th className="px-3 py-2.5 font-semibold">Method & Flags</th>
                          <th className="px-3 py-2.5 font-semibold">Conf</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                        {selectedDocMetrics.map((m, idx) => (
                          <tr key={idx} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                            <td className="px-3 py-2.5 font-mono text-[#1b4d3e] dark:text-emerald-300 font-medium">{String(m.metric_key)}</td>
                            <td className="px-3 py-2.5 tabular-nums text-stone-700 dark:text-slate-300">
                              {m.value !== null ? `${m.value} ${m.unit}` : String(m.value_text || "")}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums font-semibold text-stone-900 dark:text-white">
                              {m.normalized_value !== null ? `${m.normalized_value} ${m.normalized_unit}` : "-"}
                            </td>
                            <td className="px-3 py-2.5 text-stone-600 dark:text-slate-300">{String(m.year)}</td>
                            <td className="px-3 py-2.5 text-stone-600 dark:text-slate-300">{String(m.facility)}</td>
                            <td className="px-3 py-2.5 font-mono text-[#1b4d3e] dark:text-emerald-300">{String(m.page_or_cell_ref)}</td>
                            <td className="px-3 py-2.5 text-stone-700 dark:text-slate-300">
                              <span>{String(m.extraction_method)}</span>
                              {Boolean(m.is_hidden_sheet) && (
                                <span className="ml-1.5 px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-950 text-amber-900 dark:text-amber-300 text-[10px] font-semibold">
                                  HIDDEN
                                </span>
                              )}
                              {Boolean(m.is_estimated) && (
                                <span className="ml-1.5 px-1.5 py-0.5 rounded bg-orange-100 dark:bg-orange-950 text-orange-800 dark:text-orange-300 text-[10px] font-semibold">
                                  EST
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2.5 font-mono text-stone-700 dark:text-slate-300">{Number(m.confidence).toFixed(2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: QUESTIONNAIRE INTELLIGENCE */}
          {tab === "questionnaire" && (
            <div className="space-y-4">
              {answers.length > 0 && <QuestionnaireCoverageChart answers={answers} total={answersTotal} />}

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">
                    Auto-Filled Responses ({answersTotal} Questions)
                  </h2>
                  <p className="text-xs text-stone-500 dark:text-slate-400">
                    Click <strong>Lineage</strong> on any question to trace Agent → Document/Cell → Formula → Approval History
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-stone-400 absolute left-2.5 top-2" />
                    <input
                      value={answerSearch}
                      onChange={(e) => {
                        setAnswerPage(0);
                        setAnswerSearch(e.target.value);
                      }}
                      placeholder="Filter questions or metric..."
                      className="pl-8 pr-3 py-1.5 bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e]"
                    />
                  </div>
                  <select
                    value={answerStatusFilter}
                    onChange={(e) => {
                      setAnswerPage(0);
                      setAnswerStatusFilter(e.target.value);
                    }}
                    className="px-2.5 py-1.5 bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg text-xs text-stone-900 dark:text-white focus:outline-none focus:border-[#1b4d3e]"
                  >
                    <option value="">All Statuses</option>
                    <option value="ANSWERED">ANSWERED</option>
                    <option value="APPROVED">APPROVED</option>
                    <option value="CONFLICT_ESCALATED">CONFLICT ESCALATED</option>
                    <option value="MISSING_DISCLOSURE">MISSING DISCLOSURE</option>
                  </select>
                </div>
              </div>

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-[#ece4d0] dark:bg-[#0f1e18] text-stone-700 dark:text-slate-300 border-b border-[#ddd4be] dark:border-[#213d31]">
                      <tr>
                        <th className="p-3 font-semibold">Code</th>
                        <th className="p-3 font-semibold">Question Prompt</th>
                        <th className="p-3 font-semibold">Mapped Metric</th>
                        <th className="p-3 font-semibold">Answer</th>
                        <th className="p-3 font-semibold">Status</th>
                        <th className="p-3 font-semibold">Citations</th>
                        <th className="p-3 text-right font-semibold">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                      {answers.map((a) => (
                        <tr key={a.id} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25] transition">
                          <td className="p-3 font-mono text-stone-600 dark:text-slate-400 whitespace-nowrap">{a.external_code}</td>
                          <td className="p-3 max-w-sm text-stone-800 dark:text-slate-200">{a.question_text}</td>
                          <td className="p-3 font-mono text-[#1b4d3e] dark:text-emerald-300 font-medium whitespace-nowrap">
                            {a.mapped_metric_key || "-"}
                          </td>
                          <td className="p-3 font-semibold text-stone-900 dark:text-white tabular-nums">
                            {a.answer_value} {a.unit}
                          </td>
                          <td className="p-3">
                            <StatusBadge label={a.status} />
                          </td>
                          <td className="p-3 max-w-xs text-[11px] text-stone-500 dark:text-slate-400 truncate" title={a.evidence_refs?.join(" | ")}>
                            {a.evidence_refs?.slice(0, 2).join(" | ") || "None"}
                          </td>
                          <td className="p-3 whitespace-nowrap text-right space-x-2.5">
                            <button
                              onClick={async () => {
                                setShowRawLineage(false);
                                setLineageData(await api.getAnswerLineage(a.id));
                              }}
                              className="text-[#1b4d3e] dark:text-emerald-400 hover:underline font-semibold"
                            >
                              Lineage
                            </button>
                            {a.status === "ANSWERED" && canApprove && (
                              <button
                                onClick={async () => {
                                  await api.approveAnswer(a.id, {
                                    action: "APPROVED",
                                    rationale: "Verified against primary evidence in UI",
                                    actor: user.full_name,
                                  });
                                  await refreshAnswers(selectedWfId, answerPage);
                                  notify(`Approved ${a.external_code}`);
                                }}
                                className="text-emerald-700 dark:text-teal-300 hover:underline font-semibold"
                              >
                                Approve
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                      {answers.length === 0 && (
                        <tr>
                          <td colSpan={7} className="p-8 text-center text-stone-500 dark:text-slate-400">
                            No questionnaire answers yet. Launch a workflow with a questionnaire selected.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
                {answersTotal > PAGE_SIZE && (
                  <div className="px-4 py-2.5 bg-[#ece4d0] dark:bg-[#0f1e18] border-t border-[#ddd4be] dark:border-[#213d31] flex items-center justify-between text-xs text-stone-600 dark:text-slate-300">
                    <span>
                      Page {answerPage + 1} of {totalPages} ({answersTotal} total)
                    </span>
                    <div className="flex gap-1.5">
                      <button
                        disabled={answerPage === 0}
                        onClick={() => setAnswerPage((p) => Math.max(0, p - 1))}
                        className="px-2.5 py-1 rounded bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] disabled:opacity-40 flex items-center gap-1"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" /> Prev
                      </button>
                      <button
                        disabled={answerPage + 1 >= totalPages}
                        onClick={() => setAnswerPage((p) => p + 1)}
                        className="px-2.5 py-1 rounded bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] disabled:opacity-40 flex items-center gap-1"
                      >
                        Next <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: CONFLICTS & APPROVALS */}
          {tab === "conflicts" && (
            <div className="space-y-4">
              {!canApprove && (
                <div className="bg-[#fbf5e3] dark:bg-amber-950/40 border border-[#e8d59e] dark:border-amber-800 rounded-xl p-3 text-xs text-[#7c5a10] dark:text-amber-200 flex items-center gap-2">
                  <Lock className="w-4 h-4 shrink-0" />
                  Conflict resolution & final approvals require <strong>ESG Lead</strong> or <strong>Admin</strong> role (signed in as <code>{user.role}</code>).
                </div>
              )}

              {(wfDetail?.conflicts || []).length === 0 ? (
                <EmptyState
                  icon={CheckCircle2}
                  title="No Data Conflicts Escalated"
                  description="Run a workflow across multi-source documents to inspect cross-period, boundary, unit, or actual-vs-estimated escalations."
                />
              ) : (
                (wfDetail?.conflicts || []).map((c) => {
                  const form = conflictInputs[c.id] || {
                    value: c.candidates?.[0]?.comparable_value ? String(c.candidates[0].comparable_value) : "",
                    unit: c.candidates?.[0]?.comparable_unit || "",
                    notes: "",
                  };
                  return (
                    <div key={c.id} className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <AlertTriangle className="w-4 h-4 text-orange-600 dark:text-orange-400" />
                          <span className="text-sm font-semibold text-stone-900 dark:text-white font-mono">{c.metric_key}</span>
                          <StatusBadge label={c.conflict_type} />
                          <StatusBadge label={c.status} />
                        </div>
                        <span className="text-xs font-mono text-stone-500 dark:text-slate-400">Severity: {c.severity}</span>
                      </div>
                      <p className="text-xs text-stone-700 dark:text-slate-300">{c.description}</p>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {c.candidates.map((cand, idx) => (
                          <div key={idx} className="bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-3 text-xs space-y-1.5">
                            <div className="flex justify-between items-center font-semibold text-[#1b4d3e] dark:text-emerald-300">
                              <span className="tabular-nums">
                                {cand.raw_value} {cand.raw_unit}{" "}
                                <span className="text-stone-500 dark:text-slate-400 font-normal">
                                  (Norm: {cand.comparable_value} {cand.comparable_unit})
                                </span>
                              </span>
                              {canApprove && (
                                <button
                                  onClick={() =>
                                    setConflictInputs((prev) => ({
                                      ...prev,
                                      [c.id]: {
                                        value: String(cand.comparable_value),
                                        unit: cand.comparable_unit,
                                        notes: `Verified authoritative source: ${cand.source_label} (${cand.page_or_cell_ref})`,
                                      },
                                    }))
                                  }
                                  className="text-[#1b4d3e] dark:text-emerald-300 hover:underline text-[11px] font-semibold"
                                >
                                  Select Candidate
                                </button>
                              )}
                            </div>
                            <div className="text-stone-700 dark:text-slate-300">
                              Source: {cand.source_label} · Ref: <code className="text-[#1b4d3e] dark:text-emerald-300 font-mono">{cand.page_or_cell_ref}</code>
                            </div>
                            <div className="text-stone-500 dark:text-slate-400 flex flex-wrap gap-2 text-[11px]">
                              <span>FY{cand.year}</span>
                              <span>·</span>
                              <span>{cand.boundary}</span>
                              <span>·</span>
                              <span>{cand.is_estimated ? "ESTIMATED" : "ACTUAL METERED"}</span>
                              {cand.is_hidden_sheet && (
                                <span className="px-1.5 py-0.2 rounded bg-amber-100 dark:bg-amber-950 text-amber-900 dark:text-amber-300 font-semibold">HIDDEN SHEET</span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>

                      {c.status === "OPEN" ? (
                        canApprove && (
                          <div className="space-y-1.5 pt-3 border-t border-[#ece5d5] dark:border-[#213d31]">
                            <div className="flex flex-wrap gap-2">
                              <input
                                placeholder="Authoritative value"
                                value={form.value}
                                onChange={(e) =>
                                  setConflictInputs((p) => ({ ...p, [c.id]: { ...form, value: e.target.value } }))
                                }
                                className="bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs w-40 focus:outline-none focus:border-[#1b4d3e]"
                              />
                              <input
                                placeholder="Unit"
                                value={form.unit}
                                onChange={(e) =>
                                  setConflictInputs((p) => ({ ...p, [c.id]: { ...form, unit: e.target.value } }))
                                }
                                className="bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs w-24 focus:outline-none focus:border-[#1b4d3e]"
                              />
                              <input
                                placeholder="Enter audit justification (or click Select Candidate above)..."
                                value={form.notes}
                                onChange={(e) =>
                                  setConflictInputs((p) => ({ ...p, [c.id]: { ...form, notes: e.target.value } }))
                                }
                                className="bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-1.5 text-xs flex-1 min-w-[220px] focus:outline-none focus:border-[#1b4d3e]"
                              />
                              <button
                                onClick={() => handleResolveConflict(c.id, "RESOLVED")}
                                className="px-4 py-1.5 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-xs font-semibold text-[#f4efe1] transition shadow-sm"
                              >
                                Approve & Resolve
                              </button>
                            </div>
                            {!form.notes && (
                              <p className="text-[11px] text-amber-700 dark:text-amber-300">
                                Tip: Click "Select Candidate" above or enter a brief audit justification (min 3 chars) to enable resolution.
                              </p>
                            )}
                          </div>
                        )
                      ) : (
                        <div className="text-xs text-[#143326] dark:text-emerald-200 bg-[#edf5f0] dark:bg-emerald-950/50 border border-[#bdd8c8] dark:border-emerald-800 rounded-lg p-3">
                          Resolved to <strong>{c.resolved_value} {c.resolved_unit}</strong> by {c.resolved_by} —{" "}
                          {c.resolution_notes}
                        </div>
                      )}
                    </div>
                  );
                })
              )}

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-2.5">
                <h3 className="text-sm font-semibold text-stone-900 dark:text-white">
                  Immutable Approval & Governance History ({wfDetail?.approvals.length || 0})
                </h3>
                <div className="space-y-1.5 text-xs">
                  {(wfDetail?.approvals || []).map((ap, i) => (
                    <div key={i} className="p-2.5 bg-[#f8f5ec] dark:bg-[#0d1914] rounded-lg border border-[#ddd4be] dark:border-[#213d31] flex justify-between gap-2">
                      <div>
                        <span className="font-semibold text-[#1b4d3e] dark:text-emerald-300">{String(ap.action)}</span> by{" "}
                        <span className="text-stone-900 dark:text-white font-medium">{String(ap.actor)}</span>: {String(ap.previous_value)} →{" "}
                        <span className="text-emerald-700 dark:text-emerald-300 font-medium">{String(ap.new_value)}</span> ({String(ap.rationale)})
                      </div>
                      <span className="text-stone-500 dark:text-slate-400 font-mono whitespace-nowrap">
                        {String(ap.created_at).slice(0, 19)}
                      </span>
                    </div>
                  ))}
                  {(wfDetail?.approvals || []).length === 0 && (
                    <p className="text-xs text-stone-500 dark:text-slate-400">No human approvals or conflict resolutions recorded yet.</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: CALCULATIONS & COMPLIANCE */}
          {tab === "compliance" && (
            <div className="space-y-5">
              {wfDetail && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <ScopeEmissionsChart calculations={wfDetail.calculations} />
                  <ComplianceSummaryCard findings={wfDetail.compliance_findings} />
                </div>
              )}

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-[#ddd4be] dark:border-[#213d31] bg-[#ece4d0] dark:bg-[#0f1e18] flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">
                    Deterministic Calculation Audit Ledger (Registry v2025.1)
                  </h2>
                  <span className="text-xs text-stone-600 dark:text-slate-400">{emissionFactors.length} factors loaded</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-[#f4efe1] dark:bg-[#0d1914] text-stone-600 dark:text-slate-400 border-b border-[#ddd4be] dark:border-[#213d31]">
                      <tr>
                        <th className="p-3 font-semibold">Metric</th>
                        <th className="p-3 font-semibold">Scope</th>
                        <th className="p-3 font-semibold">Result</th>
                        <th className="p-3 font-semibold">Emission Factor</th>
                        <th className="p-3 font-semibold">Step-by-Step Trace</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                      {(wfDetail?.calculations || []).map((c) => (
                        <tr key={c.id} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                          <td className="p-3 font-mono text-[#1b4d3e] dark:text-emerald-300 font-medium">{c.metric_key}</td>
                          <td className="p-3 whitespace-nowrap text-stone-700 dark:text-slate-300">{c.scope}</td>
                          <td className="p-3 font-bold text-stone-900 dark:text-white tabular-nums whitespace-nowrap">
                            {c.result_value} {c.result_unit}
                          </td>
                          <td className="p-3 text-[#1b4d3e] dark:text-emerald-300 font-mono">
                            {c.emission_factor_id} (v{c.emission_factor_version})
                          </td>
                          <td className="p-3 text-stone-600 dark:text-slate-300">{c.calculation_steps.join(" → ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-[#ddd4be] dark:border-[#213d31] bg-[#ece4d0] dark:bg-[#0f1e18]">
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">
                    Multi-Framework Compliance Matrix (Missing Disclosure vs Non-Compliance)
                  </h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-[#f4efe1] dark:bg-[#0d1914] text-stone-600 dark:text-slate-400 border-b border-[#ddd4be] dark:border-[#213d31]">
                      <tr>
                        <th className="p-3 font-semibold">Framework</th>
                        <th className="p-3 font-semibold">Code</th>
                        <th className="p-3 font-semibold">Requirement</th>
                        <th className="p-3 font-semibold">Pillar</th>
                        <th className="p-3 font-semibold">Status</th>
                        <th className="p-3 font-semibold">Assessment Detail</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                      {(wfDetail?.compliance_findings || []).map((f) => (
                        <tr key={f.id} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                          <td className="p-3 font-semibold text-stone-900 dark:text-white">{f.framework}</td>
                          <td className="p-3 font-mono text-[#1b4d3e] dark:text-emerald-300 whitespace-nowrap">{f.requirement_code}</td>
                          <td className="p-3 text-stone-800 dark:text-slate-200">{f.title}</td>
                          <td className="p-3 text-stone-600 dark:text-slate-300">{f.pillar}</td>
                          <td className="p-3">
                            <StatusBadge label={f.status} />
                          </td>
                          <td className="p-3 text-stone-600 dark:text-slate-300">{f.finding_detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 6: OBSERVABILITY & BENCHMARKS */}
          {tab === "observability" && (
            <div className="space-y-5">
              {benchmark && Boolean(benchmark.available) && (
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
                  <StatCard
                    label="Extraction Accuracy"
                    value={`${String(benchmark.extraction_accuracy_pct)}%`}
                    subtext={`${String(benchmark.extraction_matched)} ground-truth metrics`}
                    icon={CheckCircle2}
                    accent="forest"
                  />
                  <StatCard
                    label="Auto-Fill Accuracy (50Q)"
                    value={`${String(benchmark.autofill_accuracy_pct)}%`}
                    subtext={`${String(benchmark.autofill_matched)} answers verified`}
                    icon={FileSpreadsheet}
                    accent="sage"
                  />
                  <StatCard
                    label="Evidence Coverage"
                    value={`${String(benchmark.evidence_coverage_pct)}%`}
                    subtext="Primary / calculated provenance"
                    icon={ShieldCheck}
                    accent="forest"
                  />
                  <StatCard
                    label="Validation Pass Rate"
                    value={`${String(benchmark.validation_pass_rate_pct)}%`}
                    subtext={`${String(benchmark.validation_checks_passed)} guardrail checks`}
                    icon={Award}
                    accent="amber"
                  />
                </div>
              )}

              {wfDetail && <AgentLatencyWaterfall executions={wfDetail.executions} />}

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-[#ddd4be] dark:border-[#213d31] bg-[#ece4d0] dark:bg-[#0f1e18]">
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">Per-Agent Execution Telemetry</h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-[#f4efe1] dark:bg-[#0d1914] text-stone-600 dark:text-slate-400 border-b border-[#ddd4be] dark:border-[#213d31]">
                      <tr>
                        <th className="p-3 font-semibold">Agent</th>
                        <th className="p-3 font-semibold">Attempt</th>
                        <th className="p-3 font-semibold">Status</th>
                        <th className="p-3 font-semibold">Mode</th>
                        <th className="p-3 font-semibold">Latency</th>
                        <th className="p-3 font-semibold">Tokens</th>
                        <th className="p-3 font-semibold">Cost</th>
                        <th className="p-3 font-semibold">Tools / Error</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                      {(wfDetail?.executions || []).map((ex) => (
                        <tr key={ex.id} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                          <td className="p-3 font-mono text-stone-900 dark:text-white font-medium">{ex.agent_name}</td>
                          <td className="p-3 font-mono text-stone-600 dark:text-slate-300">#{ex.attempt} (retries: {ex.retries})</td>
                          <td className="p-3"><StatusBadge label={ex.status} /></td>
                          <td className="p-3 text-stone-700 dark:text-slate-300">{ex.mode}</td>
                          <td className="p-3 font-mono tabular-nums text-stone-800 dark:text-slate-200">{ex.latency_ms.toFixed(1)} ms</td>
                          <td className="p-3 font-mono tabular-nums text-stone-700 dark:text-slate-300">{ex.tokens_in + ex.tokens_out}</td>
                          <td className="p-3 font-mono tabular-nums text-stone-700 dark:text-slate-300">${ex.cost_usd.toFixed(5)}</td>
                          <td className="p-3 text-stone-600 dark:text-slate-300">
                            {ex.error_message ? (
                              <span className="text-rose-600 dark:text-rose-400 font-medium">{ex.error_message}</span>
                            ) : (
                              ex.tool_calls.map((t) => String(t.tool)).join(", ")
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3">
                <h2 className="text-sm font-semibold text-stone-900 dark:text-white">Dynamic 12-Agent Registry & I/O Contracts</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {agents.map((a) => (
                    <div key={a.name} className="bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-3.5 text-xs space-y-2">
                      <div className="flex justify-between items-center gap-2">
                        <span className="font-semibold text-stone-900 dark:text-white">{a.display_name}</span>
                        <StatusBadge label={a.status} />
                      </div>
                      <div className="text-[11px] text-stone-500 dark:text-slate-400 font-mono">
                        Runs: {a.total_runs} · Failures: {a.total_failures} · Avg: {a.avg_latency_ms} ms
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {a.tools.map((t) => (
                          <span key={t} className="px-1.5 py-0.5 rounded bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] text-[10px] text-[#1b4d3e] dark:text-emerald-300 font-mono">
                            {t}
                          </span>
                        ))}
                      </div>
                      <button
                        onClick={() => setSelectedAgentSchema(a)}
                        className="text-[#1b4d3e] dark:text-emerald-400 hover:underline text-[11px] font-semibold"
                      >
                        Inspect I/O JSON Schema →
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 7: AUDIT REPORT */}
          {tab === "report" && (
            <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-5 shadow-sm space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ddd4be] dark:border-[#213d31] pb-3">
                <div>
                  <h2 className="text-sm font-semibold text-stone-900 dark:text-white">Audit-Ready ESG Disclosure Report</h2>
                  <p className="text-xs text-stone-500 dark:text-slate-400">
                    Generated autonomously from verified metrics, calculations, and compliance findings
                  </p>
                </div>
                {wfDetail?.workflow.report_markdown && (
                  <button
                    onClick={() => {
                      const blob = new Blob([wfDetail.workflow.report_markdown || ""], { type: "text/markdown" });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement("a");
                      a.href = url;
                      a.download = `esg_report_${wfDetail.workflow.company.replace(/\s+/g, "_")}.md`;
                      a.click();
                    }}
                    className="px-3.5 py-2 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-xs font-semibold text-[#f4efe1] flex items-center gap-1.5 transition shadow-sm"
                  >
                    <Download className="w-3.5 h-3.5" /> Export Markdown
                  </button>
                )}
              </div>
              {wfDetail?.workflow.report_markdown ? (
                <MarkdownReportView markdown={wfDetail.workflow.report_markdown} />
              ) : (
                <EmptyState
                  icon={Award}
                  title="No Report Generated Yet"
                  description="Run the 12-agent workflow to compile the full Scope 1/2/3 inventory, conflict matrix, and compliance report."
                />
              )}
            </div>
          )}

          {/* TAB 8: USER PROFILE & ROLES */}
          {tab === "profile" && (
            <ProfileView
              user={user}
              theme={theme}
              onThemeChange={applyTheme}
              onUserUpdated={setUser}
              onNotify={notify}
            />
          )}
        </main>
      </div>

      {/* Audit Lineage Slide-Over Drawer */}
      <SlideOverDrawer
        open={Boolean(lineageData)}
        title="End-to-End Answer Audit Lineage"
        subtitle="Traceable chain from Question → Agent Execution → Source Document/Cell → Deterministic Formula → Approval"
        onClose={() => setLineageData(null)}
      >
        {lineageData && (
          <div className="space-y-4 text-xs">
            <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-3.5 space-y-1 shadow-xs">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500 dark:text-slate-400">1. Questionnaire Inquiry</div>
              <div className="text-sm font-semibold text-stone-900 dark:text-white">
                {String((lineageData.question as Record<string, unknown>)?.text || "")}
              </div>
              <div className="text-[11px] font-mono text-[#1b4d3e] dark:text-emerald-300">
                Code: {String((lineageData.question as Record<string, unknown>)?.code || "")} · Ref:{" "}
                {String((lineageData.question as Record<string, unknown>)?.framework_ref || "-")}
              </div>
            </div>

            <div className="bg-[#edf5f0] dark:bg-emerald-950/60 border border-[#bdd8c8] dark:border-emerald-800 rounded-xl p-3.5 space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#1b4d3e] dark:text-emerald-300">2. Verified Answer & Rationale</div>
              <div className="text-base font-bold text-stone-900 dark:text-white">
                {String((lineageData.answer as Record<string, unknown>)?.value || "")}{" "}
                {String((lineageData.answer as Record<string, unknown>)?.unit || "")}
              </div>
              <p className="text-stone-700 dark:text-slate-200">{String((lineageData.answer as Record<string, unknown>)?.rationale || "")}</p>
            </div>

            {Boolean(lineageData.agent_task) && (
              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-3.5 space-y-1 shadow-xs">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500 dark:text-slate-400">3. Responsible Agent Task</div>
                <div className="font-mono text-stone-800 dark:text-slate-200">
                  Agent: {String((lineageData.agent_task as Record<string, unknown>).agent_name)} · Attempt #
                  {String((lineageData.agent_task as Record<string, unknown>).attempt)} · Latency:{" "}
                  {String((lineageData.agent_task as Record<string, unknown>).latency_ms)} ms
                </div>
              </div>
            )}

            {Array.isArray(lineageData.extracted_sources) && lineageData.extracted_sources.length > 0 && (
              <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-3.5 space-y-2 shadow-xs">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-stone-500 dark:text-slate-400">
                  4. Source Documents & Page/Cell References
                </div>
                {(lineageData.extracted_sources as Array<Record<string, unknown>>).map((src, i) => (
                  <div key={i} className="bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] rounded-lg p-2.5 space-y-1">
                    <div className="font-semibold text-stone-900 dark:text-white">
                      {String(src.document)} · <code className="text-[#1b4d3e] dark:text-emerald-300 font-mono">{String(src.page_or_cell_ref)}</code>
                    </div>
                    <div className="text-stone-600 dark:text-slate-300">
                      Method: {String(src.extraction_method)} · Confidence: {String(src.confidence)}
                    </div>
                    <div className="text-[11px] text-stone-600 dark:text-slate-400 italic">"{String(src.raw_snippet)}"</div>
                  </div>
                ))}
              </div>
            )}

            {Boolean(lineageData.calculation) && (
              <div className="bg-[#fbf5e3] dark:bg-amber-950/40 border border-[#e8d59e] dark:border-amber-800 rounded-xl p-3.5 space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#7c5a10] dark:text-amber-300">
                  5. Deterministic Calculation Guardrail
                </div>
                <div className="font-mono text-stone-900 dark:text-white font-medium">
                  {String((lineageData.calculation as Record<string, unknown>).formula)}
                </div>
                <div className="text-stone-600 dark:text-slate-300">
                  Factor: {String((lineageData.calculation as Record<string, unknown>).emission_factor_id)} —{" "}
                  {String((lineageData.calculation as Record<string, unknown>).emission_factor_source)}
                </div>
              </div>
            )}

            <button
              onClick={() => setShowRawLineage((v) => !v)}
              className="text-xs text-stone-600 dark:text-slate-400 hover:text-stone-900 dark:hover:text-white underline"
            >
              {showRawLineage ? "Hide Raw JSON Payload" : "View Raw JSON Lineage Payload"}
            </button>
            {showRawLineage && (
              <pre className="text-[11px] bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] p-3 rounded-xl overflow-x-auto text-stone-800 dark:text-slate-200">
                {JSON.stringify(lineageData, null, 2)}
              </pre>
            )}
          </div>
        )}
      </SlideOverDrawer>

      {/* Agent Schema Slide-Over Drawer */}
      <SlideOverDrawer
        open={Boolean(selectedAgentSchema)}
        title={selectedAgentSchema ? `${selectedAgentSchema.display_name} — I/O Contract` : ""}
        subtitle={selectedAgentSchema?.description}
        onClose={() => setSelectedAgentSchema(null)}
      >
        {selectedAgentSchema && (
          <pre className="text-[11px] bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] p-3.5 rounded-xl overflow-x-auto text-stone-800 dark:text-slate-200">
            {JSON.stringify(
              {
                tools: selectedAgentSchema.tools,
                input_schema: selectedAgentSchema.input_schema,
                output_schema: selectedAgentSchema.output_schema,
              },
              null,
              2
            )}
          </pre>
        )}
      </SlideOverDrawer>
    </div>
  );
}
