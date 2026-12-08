import React from "react";
import { AnswerRow, CalculationItem, ComplianceItem, ExecutionRecord } from "../api";

export function ScopeEmissionsChart({ calculations }: { calculations: CalculationItem[] }) {
  const getVal = (key: string) => calculations.find((c) => c.metric_key === key)?.result_value ?? 0;
  const segments = [
    { label: "Scope 1 (Direct)", value: getVal("scope_1_tco2e"), hex: "#1b4d3e", bar: "bg-[#1b4d3e] dark:bg-emerald-500" },
    { label: "Scope 2 (Location)", value: getVal("scope_2_location_tco2e"), hex: "#2d6a4f", bar: "bg-[#2d6a4f] dark:bg-teal-500" },
    { label: "Scope 2 (Market)", value: getVal("scope_2_market_tco2e"), hex: "#52b788", bar: "bg-[#52b788]" },
    { label: "Scope 3 (Value Chain)", value: getVal("scope_3_tco2e"), hex: "#b47b2b", bar: "bg-[#b47b2b]" },
  ];
  const totalLocAndS1S3 = segments[0].value + segments[1].value + segments[3].value;
  const donutParts = [segments[0], segments[1], segments[3]];
  const donutSum = Math.max(0.001, donutParts.reduce((s, p) => s + p.value, 0));

  const r = 46;
  const circ = 2 * Math.PI * r;
  let cumulative = 0;

  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white">GHG Inventory Mix (tCO2e)</h3>
          <p className="text-xs text-stone-500 dark:text-slate-400">Deterministic Scope 1, 2 (Location/Market) & 3 breakdown</p>
        </div>
        <span className="text-[11px] font-mono font-semibold text-[#1b4d3e] dark:text-emerald-300 bg-[#edf5f0] dark:bg-emerald-950/60 border border-[#bdd8c8] dark:border-emerald-800 px-2 py-0.5 rounded">
          Factor v2025.1
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
        <div className="sm:col-span-5 flex items-center justify-center relative">
          <svg viewBox="0 0 120 120" className="w-36 h-36 -rotate-90">
            <circle cx="60" cy="60" r={r} fill="none" className="stroke-[#efe9dc] dark:stroke-[#1d352b]" strokeWidth="14" />
            {totalLocAndS1S3 > 0 &&
              donutParts.map((part) => {
                const len = (part.value / donutSum) * circ;
                const offset = -cumulative;
                cumulative += len;
                return (
                  <circle
                    key={part.label}
                    cx="60"
                    cy="60"
                    r={r}
                    fill="none"
                    stroke={part.hex}
                    strokeWidth="14"
                    strokeDasharray={`${len} ${circ}`}
                    strokeDashoffset={offset}
                    strokeLinecap="butt"
                  />
                );
              })}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none">
            <span className="text-[10px] uppercase tracking-wider text-stone-400 font-semibold">Total</span>
            <span className="text-sm font-bold text-stone-900 dark:text-white tabular-nums">
              {(totalLocAndS1S3 / 1000).toFixed(1)}k
            </span>
            <span className="text-[10px] text-stone-500 dark:text-slate-400">tCO2e</span>
          </div>
        </div>

        <div className="sm:col-span-7 space-y-2.5">
          {segments.map((s) => {
            const maxV = Math.max(1, ...segments.map((x) => x.value));
            const pct = Math.max(2, Math.round((s.value / maxV) * 100));
            return (
              <div key={s.label} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="text-stone-700 dark:text-slate-300 font-medium flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full" style={{ backgroundColor: s.hex }} />
                    {s.label}
                  </span>
                  <span className="font-mono font-semibold text-stone-900 dark:text-white tabular-nums">
                    {s.value.toLocaleString(undefined, { maximumFractionDigits: 1 })}
                  </span>
                </div>
                <div className="h-2 w-full bg-[#f3efe6] dark:bg-[#0d1914] rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${s.bar}`}
                    style={{ width: `${s.value > 0 ? pct : 0}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function ComplianceSummaryCard({ findings }: { findings: ComplianceItem[] }) {
  const frameworks = Array.from(new Set(findings.map((f) => f.framework)));
  const counts = [
    { key: "COMPLIANT", label: "Compliant", color: "bg-[#1b4d3e] dark:bg-emerald-500", text: "text-[#1b4d3e] dark:text-emerald-300" },
    { key: "PARTIAL", label: "Partial", color: "bg-[#52b788]", text: "text-[#2d6a4f] dark:text-teal-300" },
    { key: "CONFLICT_ESCALATED", label: "Conflict", color: "bg-orange-500", text: "text-orange-700 dark:text-orange-300" },
    { key: "MISSING_DISCLOSURE", label: "Missing", color: "bg-[#b47b2b]", text: "text-[#8c5e14] dark:text-amber-300" },
    { key: "NON_COMPLIANCE_FINDING", label: "Non-Comp", color: "bg-rose-600", text: "text-rose-700 dark:text-rose-300" },
    { key: "NOT_APPLICABLE", label: "N/A", color: "bg-stone-400", text: "text-stone-600 dark:text-slate-400" },
  ].map((item) => ({
    ...item,
    count: findings.filter((f) => f.status === item.key).length,
  }));

  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3.5">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white">Framework Compliance Posture</h3>
          <p className="text-xs text-stone-500 dark:text-slate-400">Per-standard breakdown across applicability & materiality checks</p>
        </div>
        <span className="text-xs font-mono text-stone-500 dark:text-slate-400">{findings.length} rules</span>
      </div>

      {frameworks.length > 0 ? (
        <div className="space-y-2">
          {frameworks.map((fw) => {
            const fwRows = findings.filter((f) => f.framework === fw);
            const tot = Math.max(1, fwRows.length);
            const comp = fwRows.filter((f) => f.status === "COMPLIANT").length;
            const part = fwRows.filter((f) => f.status === "PARTIAL").length;
            const conf = fwRows.filter((f) => f.status === "CONFLICT_ESCALATED").length;
            const miss = fwRows.filter((f) => f.status === "MISSING_DISCLOSURE").length;
            const nonc = fwRows.filter((f) => f.status === "NON_COMPLIANCE_FINDING").length;
            return (
              <div key={fw} className="space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="font-semibold text-stone-800 dark:text-slate-200">{fw}</span>
                  <span className="text-stone-500 dark:text-slate-400 font-mono">
                    {comp}/{fwRows.length} compliant
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-[#f3efe6] dark:bg-[#0d1914] overflow-hidden flex border border-[#ddd4be] dark:border-[#213d31]">
                  {comp > 0 && <div className="bg-[#1b4d3e] dark:bg-emerald-500" style={{ width: `${(comp / tot) * 100}%` }} />}
                  {part > 0 && <div className="bg-[#52b788]" style={{ width: `${(part / tot) * 100}%` }} />}
                  {conf > 0 && <div className="bg-orange-500" style={{ width: `${(conf / tot) * 100}%` }} />}
                  {miss > 0 && <div className="bg-[#b47b2b]" style={{ width: `${(miss / tot) * 100}%` }} />}
                  {nonc > 0 && <div className="bg-rose-600" style={{ width: `${(nonc / tot) * 100}%` }} />}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <p className="text-xs text-stone-400">Run a workflow to evaluate framework compliance.</p>
      )}

      <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5 pt-1">
        {counts.map((c) => (
          <div key={c.key} className="bg-[#f8f5ec] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] rounded-lg px-2 py-1.5 text-center">
            <div className="text-[10px] text-stone-500 dark:text-slate-400 truncate">{c.label}</div>
            <div className={`text-sm font-bold tabular-nums ${c.text}`}>{c.count}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function QuestionnaireCoverageChart({ answers, total }: { answers: AnswerRow[]; total: number }) {
  const answered = answers.filter((a) => a.status === "ANSWERED" || a.status === "APPROVED").length;
  const conflict = answers.filter((a) => a.status === "CONFLICT_ESCALATED").length;
  const missing = answers.filter((a) => a.status === "MISSING_DISCLOSURE").length;
  const sampleTot = Math.max(1, answers.length);

  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white">Questionnaire Auto-Fill Distribution</h3>
          <p className="text-xs text-stone-500 dark:text-slate-400">Semantic mapping results across {total} inquiry prompts</p>
        </div>
        <span className="text-xs font-mono font-semibold text-[#1b4d3e] dark:text-emerald-300">
          {Math.round((answered / sampleTot) * 100)}% Verified
        </span>
      </div>
      <div className="h-3.5 w-full rounded-full bg-[#f3efe6] dark:bg-[#0d1914] overflow-hidden flex border border-[#ddd4be] dark:border-[#213d31]">
        <div className="bg-[#1b4d3e] dark:bg-emerald-500" style={{ width: `${(answered / sampleTot) * 100}%` }} title={`Answered: ${answered}`} />
        <div className="bg-orange-500" style={{ width: `${(conflict / sampleTot) * 100}%` }} title={`Escalated: ${conflict}`} />
        <div className="bg-[#b47b2b]" style={{ width: `${(missing / sampleTot) * 100}%` }} title={`Missing: ${missing}`} />
      </div>
      <div className="flex flex-wrap gap-4 text-xs text-stone-600 dark:text-slate-300">
        <span className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-sm bg-[#1b4d3e] dark:bg-emerald-500" /> Answered / Approved ({answered})
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-sm bg-orange-500" /> Conflict Escalated ({conflict})
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-sm bg-[#b47b2b]" /> Missing Disclosure ({missing})
        </span>
      </div>
    </div>
  );
}

export function AgentLatencyWaterfall({ executions }: { executions: ExecutionRecord[] }) {
  const maxLat = Math.max(1, ...executions.map((e) => e.latency_ms));

  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white">Agent Execution Latency Waterfall</h3>
          <p className="text-xs text-stone-500 dark:text-slate-400">Per-stage execution duration, retry attempts, and execution mode</p>
        </div>
        <span className="text-xs text-stone-500 dark:text-slate-400 font-mono">{executions.length} runs</span>
      </div>
      <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
        {executions.map((ex) => {
          const widthPct = Math.max(3, Math.round((ex.latency_ms / maxLat) * 100));
          const barColor =
            ex.status === "FAILED"
              ? "bg-rose-600"
              : ex.status === "RUNNING"
              ? "bg-[#b47b2b]"
              : "bg-[#1b4d3e] dark:bg-emerald-500";
          return (
            <div key={ex.id} className="grid grid-cols-12 items-center gap-2 text-xs">
              <div className="col-span-4 sm:col-span-3 font-mono text-stone-700 dark:text-slate-200 truncate" title={ex.agent_name}>
                {ex.agent_name}
                {ex.attempt > 1 && <span className="ml-1 text-[10px] text-[#8c5e14] dark:text-amber-300 font-semibold">#{ex.attempt}</span>}
              </div>
              <div className="col-span-6 sm:col-span-7 bg-[#f3efe6] dark:bg-[#0d1914] rounded-full h-2.5 overflow-hidden border border-[#ddd4be] dark:border-[#213d31]">
                <div className={`h-full rounded-full ${barColor}`} style={{ width: `${widthPct}%` }} />
              </div>
              <div className="col-span-2 text-right font-mono text-stone-700 dark:text-slate-300 tabular-nums">
                {ex.latency_ms.toFixed(0)} ms
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
