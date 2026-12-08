import React, { useState } from "react";
import { GitBranch, KeyRound, Lock, Mail, Moon, ShieldCheck, Sun, UserPlus } from "lucide-react";
import { api, AuthResponse } from "../api";

const DEMO_ACCOUNTS = [
  {
    role: "admin",
    label: "Administrator",
    email: "admin@esg.local",
    pass: "Admin@123",
    desc: "Full access, workflows, approvals & team role management",
  },
  {
    role: "esg_lead",
    label: "ESG Assurance Lead",
    email: "lead@esg.local",
    pass: "Lead@123",
    desc: "Run pipelines, resolve conflicts & approve disclosures",
  },
  {
    role: "analyst",
    label: "ESG Data Analyst",
    email: "analyst@esg.local",
    pass: "Analyst@123",
    desc: "Upload documents, launch workflows & inspect lineage",
  },
  {
    role: "auditor",
    label: "External Auditor",
    email: "auditor@esg.local",
    pass: "Auditor@123",
    desc: "Read-only inspection of compliance, evidence & reports",
  },
];

export function LoginView({
  theme,
  onToggleTheme,
  onAuthenticated,
}: {
  theme: "light" | "dark";
  onToggleTheme: () => void;
  onAuthenticated: (res: AuthResponse) => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("lead@esg.local");
  const [password, setPassword] = useState("Lead@123");
  const [fullName, setFullName] = useState("");
  const [jobTitle, setJobTitle] = useState("ESG Data Analyst");
  const [department, setDepartment] = useState("Sustainability");
  const [organization, setOrganization] = useState("Meridian GreenTech Ltd.");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register({ email, full_name: fullName, password, job_title: jobTitle, department, organization });
      onAuthenticated(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const quickLogin = async (accEmail: string, accPass: string) => {
    setEmail(accEmail);
    setPassword(accPass);
    setError("");
    setLoading(true);
    try {
      const res = await api.login(accEmail, accPass);
      onAuthenticated(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Quick sign-in failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#f4efe1] dark:bg-[#0b1612] text-stone-900 dark:text-[#e8f1ec] flex flex-col justify-center p-4 sm:p-8 relative">
      {/* Top-right Theme Toggle */}
      <button
        onClick={onToggleTheme}
        className="fixed top-4 right-4 px-3 py-1.5 rounded-lg bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] text-xs font-medium flex items-center gap-1.5 shadow-sm hover:border-[#1b4d3e] dark:hover:border-emerald-400 transition"
      >
        {theme === "dark" ? <Sun className="w-3.5 h-3.5 text-amber-300" /> : <Moon className="w-3.5 h-3.5 text-[#1b4d3e]" />}
        {theme === "dark" ? "Cream Light" : "Pine Dark"}
      </button>

      <div className="max-w-5xl w-full mx-auto grid grid-cols-1 lg:grid-cols-12 rounded-2xl overflow-hidden border border-[#ddd4be] dark:border-[#213d31] shadow-xl bg-[#fcf9f1] dark:bg-[#13241d]">
        {/* Left Forest Green Brand Panel */}
        <div className="lg:col-span-5 bg-[#143326] dark:bg-[#091410] text-[#f4efe1] p-7 flex flex-col justify-between gap-6">
          <div className="space-y-4">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-[#f4efe1]/15 border border-[#f4efe1]/25 flex items-center justify-center">
                <GitBranch className="w-5 h-5 text-[#d8eadf]" />
              </div>
              <div>
                <div className="text-base font-bold tracking-wider">ESG</div>
                <div className="text-[11px] text-[#cbe2d4]/80">Sustainability Intelligence Platform</div>
              </div>
            </div>

            <h2 className="text-xl font-bold leading-snug">
              Role-Based Enterprise ESG Reporting & Audit Lineage
            </h2>
            <p className="text-xs text-[#d8eadf]/85 leading-relaxed">
              Sign in with your organizational role to orchestrate the 12-agent pipeline, review evidence citations, resolve data conflicts, and inspect compliance findings.
            </p>
          </div>

          <div className="space-y-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#cbe2d4]/70 flex items-center gap-1.5">
              <ShieldCheck className="w-3.5 h-3.5" /> Quick-Sign-In Demo Roles
            </div>
            <div className="grid grid-cols-1 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.role}
                  type="button"
                  disabled={loading}
                  onClick={() => quickLogin(acc.email, acc.pass)}
                  className="text-left p-2.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 transition flex items-start justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-semibold text-white">{acc.label}</div>
                    <div className="text-[11px] text-[#cbe2d4]/80">{acc.desc}</div>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-[#f4efe1]/15 text-[10px] font-mono uppercase text-[#f4efe1] shrink-0">
                    {acc.role}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Right Form Panel */}
        <div className="lg:col-span-7 p-6 sm:p-8 flex flex-col justify-center space-y-5">
          <div className="flex items-center gap-2 border-b border-[#ddd4be] dark:border-[#213d31] pb-3">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError("");
              }}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                mode === "login"
                  ? "bg-[#1b4d3e] text-[#f4efe1]"
                  : "text-stone-600 dark:text-slate-300 hover:bg-[#f3efe6] dark:hover:bg-[#1a3128]"
              }`}
            >
              <KeyRound className="w-3.5 h-3.5" /> Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setEmail("");
                setPassword("");
                setError("");
              }}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                mode === "register"
                  ? "bg-[#1b4d3e] text-[#f4efe1]"
                  : "text-stone-600 dark:text-slate-300 hover:bg-[#f3efe6] dark:hover:bg-[#1a3128]"
              }`}
            >
              <UserPlus className="w-3.5 h-3.5" /> Register Analyst
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-200">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "register" && (
              <>
                <div>
                  <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Full Name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Rohan Sharma"
                    className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e] dark:focus:border-emerald-400"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Job Title</label>
                    <input
                      value={jobTitle}
                      onChange={(e) => setJobTitle(e.target.value)}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Department</label>
                    <input
                      value={department}
                      onChange={(e) => setDepartment(e.target.value)}
                      className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
                    />
                  </div>
                </div>
                <div>
                  <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Organization</label>
                  <input
                    value={organization}
                    onChange={(e) => setOrganization(e.target.value)}
                    className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
                  />
                </div>
              </>
            )}

            <div>
              <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Work Email</label>
              <div className="relative mt-1">
                <Mail className="w-3.5 h-3.5 text-stone-400 absolute left-3 top-2.5" />
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="lead@esg.local"
                  className="w-full pl-9 pr-3 py-2 bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg text-xs focus:outline-none focus:border-[#1b4d3e] dark:focus:border-emerald-400"
                />
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-stone-700 dark:text-slate-300">Password</label>
              <div className="relative mt-1">
                <Lock className="w-3.5 h-3.5 text-stone-400 absolute left-3 top-2.5" />
                <input
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full pl-9 pr-3 py-2 bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg text-xs focus:outline-none focus:border-[#1b4d3e] dark:focus:border-emerald-400"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-[#f4efe1] text-xs font-semibold transition shadow-sm disabled:opacity-60"
            >
              {loading ? "Authenticating..." : mode === "login" ? "Sign In to ESG Platform" : "Create Analyst Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
