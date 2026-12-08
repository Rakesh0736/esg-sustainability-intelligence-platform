import React, { useEffect, useState } from "react";
import { Check, Moon, Shield, Sun, UserCheck, Users } from "lucide-react";
import { api, UserProfile } from "../api";
import { StatusBadge } from "./ui";

const ROLE_LABELS: Record<string, string> = {
  admin: "Platform Administrator",
  esg_lead: "ESG Assurance Lead",
  analyst: "ESG Data Analyst",
  auditor: "External Auditor (Read-Only)",
};

export function ProfileView({
  user,
  theme,
  onThemeChange,
  onUserUpdated,
  onNotify,
}: {
  user: UserProfile;
  theme: "light" | "dark";
  onThemeChange: (t: "light" | "dark") => void;
  onUserUpdated: (u: UserProfile) => void;
  onNotify: (msg: string) => void;
}) {
  const [fullName, setFullName] = useState(user.full_name);
  const [jobTitle, setJobTitle] = useState(user.job_title);
  const [department, setDepartment] = useState(user.department);
  const [organization, setOrganization] = useState(user.organization);
  const [newPassword, setNewPassword] = useState("");
  const [saving, setSaving] = useState(false);

  const [teamUsers, setTeamUsers] = useState<UserProfile[]>([]);

  useEffect(() => {
    setFullName(user.full_name);
    setJobTitle(user.job_title);
    setDepartment(user.department);
    setOrganization(user.organization);
  }, [user]);

  useEffect(() => {
    if (user.role === "admin") {
      api.listUsers().then(setTeamUsers).catch(() => {});
    }
  }, [user.role]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateProfile({
        full_name: fullName,
        job_title: jobTitle,
        department,
        organization,
        theme_preference: theme,
        new_password: newPassword || undefined,
      });
      onUserUpdated(updated);
      setNewPassword("");
      onNotify("User profile updated successfully.");
    } catch (err: unknown) {
      onNotify(`Profile update failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSaving(false);
    }
  };

  const handleRoleChange = async (targetId: string, newRole: string) => {
    try {
      const updated = await api.updateUserRole(targetId, { role: newRole });
      setTeamUsers((prev) => prev.map((u) => (u.id === targetId ? updated : u)));
      onNotify(`Updated ${updated.full_name}'s role to ${newRole}`);
    } catch (err: unknown) {
      onNotify(`Role update failed: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="space-y-5">
      {/* Header Identity Card */}
      <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-[#143326] dark:bg-emerald-700 text-[#f4efe1] font-bold text-lg flex items-center justify-center shadow-sm">
            {initials || "U"}
          </div>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-base font-bold text-stone-900 dark:text-white">{user.full_name}</h2>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#edf5f0] dark:bg-emerald-950 text-[#1b4d3e] dark:text-emerald-300 border border-[#bdd8c8] dark:border-emerald-800 uppercase">
                {ROLE_LABELS[user.role] || user.role}
              </span>
            </div>
            <div className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
              {user.email} · {user.job_title} · {user.organization}
            </div>
          </div>
        </div>

        {/* Theme Switcher Pill */}
        <div className="flex items-center gap-2 bg-[#f3efe6] dark:bg-[#0d1914] p-1 rounded-xl border border-[#ddd4be] dark:border-[#213d31]">
          <button
            type="button"
            onClick={() => onThemeChange("light")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
              theme === "light"
                ? "bg-[#1b4d3e] text-[#f4efe1] shadow-xs"
                : "text-stone-600 dark:text-slate-300 hover:text-stone-900"
            }`}
          >
            <Sun className="w-3.5 h-3.5" /> Forest & Cream
          </button>
          <button
            type="button"
            onClick={() => onThemeChange("dark")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
              theme === "dark"
                ? "bg-emerald-600 text-white shadow-xs"
                : "text-stone-600 dark:text-slate-300 hover:text-white"
            }`}
          >
            <Moon className="w-3.5 h-3.5" /> Deep Pine Dark
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Profile Form */}
        <form
          onSubmit={handleSaveProfile}
          className="lg:col-span-7 bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-5 shadow-sm space-y-4"
        >
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white flex items-center gap-2">
            <UserCheck className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400" /> Profile & Preferences
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Job Title</label>
              <input
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Department</label>
              <input
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">Organization</label>
              <input
                value={organization}
                onChange={(e) => setOrganization(e.target.value)}
                className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
              />
            </div>
          </div>

          <div>
            <label className="text-[11px] font-semibold text-stone-600 dark:text-slate-300">
              Change Password (optional, min 6 chars)
            </label>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Leave blank to keep current password"
              className="mt-1 w-full bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-[#1b4d3e]"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-lg bg-[#1b4d3e] hover:bg-[#143b2f] dark:bg-emerald-600 dark:hover:bg-emerald-500 text-[#f4efe1] text-xs font-semibold transition shadow-sm"
          >
            {saving ? "Saving..." : "Save Profile Changes"}
          </button>
        </form>

        {/* RBAC Permissions Card */}
        <div className="lg:col-span-5 bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-stone-900 dark:text-white flex items-center gap-2">
            <Shield className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400" /> Role Permissions ({user.role})
          </h3>
          <div className="space-y-2 text-xs">
            {[
              { key: "view_all", label: "View Dashboards, Lineage & Reports" },
              { key: "upload_docs", label: "Upload ESG Documents & Questionnaires" },
              { key: "run_workflow", label: "Launch & Resume 12-Agent Workflows" },
              { key: "resolve_conflicts", label: "Resolve Data Conflicts (Human-in-the-Loop)" },
              { key: "approve_answers", label: "Approve Questionnaire Disclosures" },
              { key: "manage_users", label: "Administer User Roles & Access" },
            ].map((perm) => {
              const allowed = user.permissions.includes(perm.key);
              return (
                <div
                  key={perm.key}
                  className={`p-2.5 rounded-lg border flex items-center justify-between ${
                    allowed
                      ? "bg-[#edf5f0] dark:bg-emerald-950/50 border-[#bdd8c8] dark:border-emerald-800/70 text-[#1b4d3e] dark:text-emerald-200"
                      : "bg-[#f8f5ec] dark:bg-[#0d1914] border-[#ddd4be] dark:border-[#1e352b] text-stone-400 dark:text-slate-500"
                  }`}
                >
                  <span>{perm.label}</span>
                  {allowed ? <Check className="w-4 h-4 shrink-0" /> : <span className="text-[10px]">LOCKED</span>}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Admin User Management */}
      {user.role === "admin" && teamUsers.length > 0 && (
        <div className="bg-[#fcf9f1] dark:bg-[#13241d] border border-[#ddd4be] dark:border-[#213d31] rounded-xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-[#ddd4be] dark:border-[#213d31] bg-[#ece4d0] dark:bg-[#0f1e18] flex items-center gap-2">
            <Users className="w-4 h-4 text-[#1b4d3e] dark:text-emerald-400" />
            <h3 className="text-sm font-semibold text-stone-900 dark:text-white">
              Organization Role & Access Directory ({teamUsers.length} Users)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#f4efe1] dark:bg-[#0d1914] text-stone-600 dark:text-slate-400 border-b border-[#ddd4be] dark:border-[#213d31]">
                <tr>
                  <th className="p-3 font-semibold">User</th>
                  <th className="p-3 font-semibold">Email</th>
                  <th className="p-3 font-semibold">Department</th>
                  <th className="p-3 font-semibold">Status</th>
                  <th className="p-3 font-semibold">Assigned Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b]">
                {teamUsers.map((u) => (
                  <tr key={u.id} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                    <td className="p-3 font-semibold text-stone-900 dark:text-white">{u.full_name}</td>
                    <td className="p-3 font-mono text-stone-600 dark:text-slate-300">{u.email}</td>
                    <td className="p-3 text-stone-600 dark:text-slate-300">{u.department}</td>
                    <td className="p-3">
                      <StatusBadge label={u.is_active ? "COMPLIANT" : "FAILED"} />
                    </td>
                    <td className="p-3">
                      <select
                        value={u.role}
                        onChange={(e) => handleRoleChange(u.id, e.target.value)}
                        className="bg-[#f4efe1] dark:bg-[#0d1914] border border-[#ddd4be] dark:border-[#244336] rounded-lg px-2.5 py-1 text-xs"
                      >
                        <option value="admin">admin</option>
                        <option value="esg_lead">esg_lead</option>
                        <option value="analyst">analyst</option>
                        <option value="auditor">auditor</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
