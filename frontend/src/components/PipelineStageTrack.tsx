import React from "react";
import { AlertCircle, CheckCircle2, Clock, Cpu, Loader2 } from "lucide-react";
import { AgentSpec, ExecutionRecord } from "../api";
import { StatusBadge } from "./ui";

export function PipelineStageTrack({
  agents,
  execByAgent,
  selectedAgent,
  onSelectAgent,
}: {
  agents: AgentSpec[];
  execByAgent: Record<string, ExecutionRecord>;
  selectedAgent: string | null;
  onSelectAgent: (name: string) => void;
}) {
  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white">12-Agent LangGraph Execution DAG</h3>
          <p className="text-xs text-stone-500 dark:text-slate-400">
            Click any agent node to inspect live execution logs, tool calls, and checkpoint state
          </p>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-stone-600 dark:text-slate-300">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-[#1b4d3e] dark:bg-emerald-400" /> Done
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-[#b47b2b]" /> Running
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-rose-600" /> Failed
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2.5">
        {agents.map((ag) => {
          const ex = execByAgent[ag.name];
          const status = ex?.status || "PENDING";
          const isSelected = selectedAgent === ag.name;

          const cardBorder = isSelected
            ? "border-[#1b4d3e] dark:border-emerald-400 bg-[#edf5f0]/70 dark:bg-emerald-950/50 ring-2 ring-[#1b4d3e]/15"
            : status === "COMPLETED"
            ? "border-[#ddd4be] dark:border-[#213d31] bg-[#fcf9f1] dark:bg-[#0f1d17] hover:border-[#9dc0ad] dark:hover:border-emerald-700"
            : status === "FAILED"
            ? "border-rose-300 dark:border-rose-800 bg-rose-50/60 dark:bg-rose-950/30 hover:border-rose-400"
            : status === "RUNNING"
            ? "border-amber-300 dark:border-amber-700 bg-amber-50/50 dark:bg-amber-950/30"
            : "border-[#ddd4be] dark:border-[#213d31] bg-[#f8f5ec] dark:bg-[#0d1914] hover:border-[#cfc6b4]";

          return (
            <button
              key={ag.name}
              type="button"
              onClick={() => onSelectAgent(ag.name)}
              className={`text-left p-3 rounded-xl border transition flex flex-col justify-between gap-2 ${cardBorder}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="w-5 h-5 rounded-md bg-[#edf5f0] dark:bg-emerald-950 border border-[#bdd8c8] dark:border-emerald-800 text-[10px] font-mono font-bold text-[#1b4d3e] dark:text-emerald-300 flex items-center justify-center shrink-0">
                    {ag.stage_order}
                  </span>
                  <span className="text-xs font-semibold text-stone-900 dark:text-white truncate">
                    {ag.display_name.replace(" Agent", "")}
                  </span>
                </div>
                {status === "COMPLETED" ? (
                  <CheckCircle2 className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400 shrink-0" />
                ) : status === "FAILED" ? (
                  <AlertCircle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
                ) : status === "RUNNING" ? (
                  <Loader2 className="w-4 h-4 text-[#b47b2b] animate-spin shrink-0" />
                ) : (
                  <Clock className="w-3.5 h-3.5 text-stone-400 shrink-0" />
                )}
              </div>

              <p className="text-[11px] text-stone-600 dark:text-slate-400 line-clamp-2 leading-relaxed">{ag.description}</p>

              <div className="pt-2 border-t border-[#ece5d5] dark:border-[#213d31] flex items-center justify-between text-[11px] text-stone-500 dark:text-slate-400">
                <span className="font-mono font-medium text-stone-700 dark:text-slate-200">
                  {ex ? `${ex.latency_ms.toFixed(0)} ms` : "Ready"}
                </span>
                <div className="flex items-center gap-1.5">
                  {ex && ex.attempt > 1 && (
                    <span className="px-1.5 py-0.5 rounded bg-[#fbf5e3] dark:bg-amber-950 text-[#8c5e14] dark:text-amber-300 text-[10px] font-mono font-semibold">
                      Retry #{ex.attempt}
                    </span>
                  )}
                  <StatusBadge label={status} />
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {selectedAgent && (
        <div className="bg-[#f6f2e8] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 space-y-2.5">
          {(() => {
            const ag = agents.find((a) => a.name === selectedAgent);
            const ex = execByAgent[selectedAgent];
            return (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Cpu className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400" />
                    <span className="text-xs font-semibold text-stone-900 dark:text-white">{ag?.display_name || selectedAgent}</span>
                    {ex && <StatusBadge label={ex.status} />}
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {ag?.tools.map((t) => (
                      <span
                        key={t}
                        className="px-2 py-0.5 rounded bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] text-[10px] font-mono text-stone-700 dark:text-emerald-300"
                      >
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
                {ex ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-stone-500 dark:text-slate-400">
                        Execution Logs
                      </div>
                      <div className="bg-[#122b21] dark:bg-[#07110d] border border-[#1d4233] rounded-lg p-2.5 text-[11px] font-mono text-[#e8f3ec] space-y-1 max-h-36 overflow-y-auto">
                        {(ex.logs || []).map((ln, idx) => (
                          <div key={idx}>{ln}</div>
                        ))}
                        {ex.error_message && <div className="text-rose-300 font-semibold">{ex.error_message}</div>}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-stone-500 dark:text-slate-400">
                        Output Summary & Telemetry
                      </div>
                      <pre className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-lg p-2.5 text-[11px] font-mono text-stone-800 dark:text-slate-200 max-h-36 overflow-auto">
                        {JSON.stringify(
                          {
                            mode: ex.mode,
                            attempt: ex.attempt,
                            tokens: ex.tokens_in + ex.tokens_out,
                            cost_usd: ex.cost_usd,
                            output_summary: ex.output_summary,
                          },
                          null,
                          2
                        )}
                      </pre>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-stone-500 dark:text-slate-400">
                    This agent has not executed in the currently selected workflow yet.
                  </p>
                )}
              </>
            );
          })()}
        </div>
      )}
    </div>
  );
}
