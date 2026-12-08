import React from "react";
import { X } from "lucide-react";

const BADGE_STYLES: Record<string, { bg: string; dot: string }> = {
  COMPLETED: { bg: "bg-[#edf5f0] dark:bg-emerald-950/60 text-[#1b4d3e] dark:text-emerald-300 border-[#bdd8c8] dark:border-emerald-800", dot: "bg-[#1b4d3e] dark:bg-emerald-400" },
  ANSWERED: { bg: "bg-[#edf5f0] dark:bg-emerald-950/60 text-[#1b4d3e] dark:text-emerald-300 border-[#bdd8c8] dark:border-emerald-800", dot: "bg-[#1b4d3e] dark:bg-emerald-400" },
  COMPLIANT: { bg: "bg-[#edf5f0] dark:bg-emerald-950/60 text-[#1b4d3e] dark:text-emerald-300 border-[#bdd8c8] dark:border-emerald-800", dot: "bg-[#1b4d3e] dark:bg-emerald-400" },
  RESOLVED: { bg: "bg-[#edf5f0] dark:bg-emerald-950/60 text-[#1b4d3e] dark:text-emerald-300 border-[#bdd8c8] dark:border-emerald-800", dot: "bg-[#1b4d3e] dark:bg-emerald-400" },
  EXTRACTED: { bg: "bg-[#edf5f0] dark:bg-emerald-950/60 text-[#1b4d3e] dark:text-emerald-300 border-[#bdd8c8] dark:border-emerald-800", dot: "bg-[#1b4d3e] dark:bg-emerald-400" },
  APPROVED: { bg: "bg-emerald-50 dark:bg-emerald-900/50 text-emerald-800 dark:text-emerald-200 border-emerald-200 dark:border-emerald-700", dot: "bg-emerald-600 dark:bg-emerald-400" },
  UPLOADED: { bg: "bg-[#ece4d0] dark:bg-stone-800 text-[#5c4b28] dark:text-amber-200 border-[#dfd4bc] dark:border-stone-700", dot: "bg-[#8c6d2e] dark:bg-amber-400" },
  RUNNING: { bg: "bg-amber-50 dark:bg-amber-950/60 text-amber-900 dark:text-amber-200 border-amber-300 dark:border-amber-700", dot: "bg-amber-600 dark:bg-amber-400 animate-ping" },
  PARTIAL: { bg: "bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-300 border-amber-200 dark:border-amber-800", dot: "bg-amber-500" },
  MISSING_DISCLOSURE: { bg: "bg-[#fbf5e3] dark:bg-yellow-950/50 text-[#7c5a10] dark:text-yellow-300 border-[#e8d59e] dark:border-yellow-800", dot: "bg-[#b47b2b] dark:bg-yellow-400" },
  CONFLICT_ESCALATED: { bg: "bg-orange-50 dark:bg-orange-950/50 text-orange-800 dark:text-orange-300 border-orange-200 dark:border-orange-800", dot: "bg-orange-500 dark:bg-orange-400" },
  OPEN: { bg: "bg-orange-50 dark:bg-orange-950/50 text-orange-800 dark:text-orange-300 border-orange-200 dark:border-orange-800", dot: "bg-orange-500 dark:bg-orange-400" },
  NON_COMPLIANCE_FINDING: { bg: "bg-rose-50 dark:bg-rose-950/50 text-rose-800 dark:text-rose-300 border-rose-200 dark:border-rose-800", dot: "bg-rose-600 dark:bg-rose-400" },
  FAILED: { bg: "bg-rose-50 dark:bg-rose-950/50 text-rose-800 dark:text-rose-300 border-rose-200 dark:border-rose-800", dot: "bg-rose-600 dark:bg-rose-400" },
  ERROR: { bg: "bg-rose-50 dark:bg-rose-950/50 text-rose-800 dark:text-rose-300 border-rose-200 dark:border-rose-800", dot: "bg-rose-600 dark:bg-rose-400" },
  PENDING: { bg: "bg-[#f3efe6] dark:bg-[#192c24] text-stone-700 dark:text-slate-300 border-[#e2dac9] dark:border-[#244336]", dot: "bg-stone-400" },
  IDLE: { bg: "bg-[#f3efe6] dark:bg-[#192c24] text-stone-700 dark:text-slate-300 border-[#e2dac9] dark:border-[#244336]", dot: "bg-stone-400" },
  NOT_APPLICABLE: { bg: "bg-[#f3efe6] dark:bg-[#192c24] text-stone-500 dark:text-slate-400 border-[#e2dac9] dark:border-[#244336]", dot: "bg-stone-400" },
};

export function StatusBadge({ label }: { label: string }) {
  const style = BADGE_STYLES[label] || {
    bg: "bg-[#f3efe6] dark:bg-[#192c24] text-stone-700 dark:text-slate-300 border-[#e2dac9] dark:border-[#244336]",
    dot: "bg-stone-400",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide rounded-full border whitespace-nowrap ${style.bg}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${style.dot}`} />
      {label.replace(/_/g, " ")}
    </span>
  );
}

export function StatCard({
  label,
  value,
  subtext,
  icon: Icon,
  accent = "forest",
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon: React.ComponentType<{ className?: string }>;
  accent?: "forest" | "sage" | "amber" | "orange" | "rose";
}) {
  const accentMap: Record<string, string> = {
    forest: "text-[#1b4d3e] dark:text-emerald-300 bg-[#edf5f0] dark:bg-emerald-950/60 border-[#bdd8c8] dark:border-emerald-800",
    sage: "text-[#2d6a4f] dark:text-teal-300 bg-[#eef6f1] dark:bg-teal-950/60 border-[#c2dccb] dark:border-teal-800",
    amber: "text-[#8c5e14] dark:text-amber-300 bg-[#fbf5e3] dark:bg-amber-950/60 border-[#e8d59e] dark:border-amber-800",
    orange: "text-orange-700 dark:text-orange-300 bg-orange-50 dark:bg-orange-950/60 border-orange-200 dark:border-orange-800",
    rose: "text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/60 border-rose-200 dark:border-rose-800",
  };
  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-4 shadow-sm flex items-start justify-between gap-3 hover:border-[#9ebca9] dark:hover:border-emerald-700 transition">
      <div className="min-w-0">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#55665c] dark:text-slate-400">{label}</div>
        <div className="text-2xl font-bold text-[#142920] dark:text-white mt-1 tabular-nums tracking-tight">{value}</div>
        {subtext && <div className="text-xs text-[#5e6e64] dark:text-slate-400 mt-1 truncate">{subtext}</div>}
      </div>
      <div className={`w-9 h-9 rounded-lg border flex items-center justify-center shrink-0 ${accentMap[accent]}`}>
        <Icon className="w-4 h-4" />
      </div>
    </div>
  );
}

export function SlideOverDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-stone-900/40 dark:bg-black/60 backdrop-blur-xs">
      <div className="w-full max-w-2xl bg-[#fcf9f1] dark:bg-[#13241d] border-l border-[#ddd4be] dark:border-[#213d31] h-full flex flex-col shadow-2xl">
        <div className="px-5 py-4 border-b border-[#ddd4be] dark:border-[#213d31] flex items-start justify-between gap-3 bg-[#ece4d0] dark:bg-[#0f1e18]">
          <div>
            <h3 className="text-sm font-semibold text-[#142920] dark:text-white">{title}</h3>
            {subtitle && <p className="text-xs text-[#4f6157] dark:text-slate-400 mt-0.5">{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#4f6157] dark:text-slate-400 hover:text-[#142920] dark:hover:text-white hover:bg-[#ddd4be] dark:hover:bg-[#1f392e] transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5 overflow-y-auto flex-1 space-y-4 bg-[#f4efe1] dark:bg-[#0b1612]">{children}</div>
      </div>
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-dashed border-[#cfc6b4] dark:border-[#2a4d3e] rounded-xl p-10 text-center flex flex-col items-center justify-center gap-2.5">
      <div className="w-11 h-11 rounded-full bg-[#edf5f0] dark:bg-emerald-950 border border-[#bdd8c8] dark:border-emerald-800 flex items-center justify-center">
        <Icon className="w-5 h-5 text-[#1b4d3e] dark:text-emerald-300" />
      </div>
      <div className="text-sm font-semibold text-stone-900 dark:text-white">{title}</div>
      <p className="text-xs text-stone-500 dark:text-slate-400 max-w-md">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
