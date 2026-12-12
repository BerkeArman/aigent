import { Lock, Plus, ShieldCheck, User } from "lucide-react";
import type { ProjectResponse } from "../api/client";

interface TopBarProps {
  ollamaOnline: boolean | null;
  ollamaUrl: string;
  projects: ProjectResponse[];
  activeProject: ProjectResponse | null;
  onSelectProject: (projectId: string) => void;
  onOpenNewProject: () => void;
  userId: string;
  onChangeUserId: (newUserId: string) => void;
}

export function TopBar({
  ollamaOnline,
  ollamaUrl,
  projects,
  activeProject,
  onSelectProject,
  onOpenNewProject,
  userId,
  onChangeUserId,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800/90 bg-zinc-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        {/* Left: Branding + Air-Gapped Health Pill */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2.5">
            <img
              src="/aigent-logo.png"
              alt="AIGENT Logo"
              className="h-9 w-9 rounded-full object-cover ring-1 ring-sky-500/40 shadow-sm shadow-sky-500/20"
            />
            <div className="flex flex-col">
              <span className="text-sm font-semibold tracking-wider text-zinc-100">
                AIGENT
              </span>
              <span className="text-[10px] uppercase tracking-widest text-zinc-500">
                Local Studio
              </span>
            </div>
          </div>

          <div
            title={ollamaUrl || "http://localhost:11434"}
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
              ollamaOnline === true
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : ollamaOnline === false
                  ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                  : "border-zinc-800 bg-zinc-900 text-zinc-400"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                ollamaOnline === true
                  ? "bg-emerald-400"
                  : ollamaOnline === false
                    ? "bg-rose-400"
                    : "bg-zinc-500"
              }`}
            />
            <ShieldCheck className="h-3.5 w-3.5 opacity-80" />
            <span>
              Ollama Air-Gapped:{" "}
              {ollamaOnline === true
                ? "Online"
                : ollamaOnline === false
                  ? "Offline"
                  : "Checking..."}
            </span>
          </div>
        </div>

        {/* Center: Project Selector + New Project + Immutable FrameworkLock Pill */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Active Project"
            value={activeProject?.project_id || ""}
            onChange={(e) => onSelectProject(e.target.value)}
            className="h-8 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 text-xs font-medium text-zinc-200 focus:border-zinc-600 focus:outline-none"
          >
            {projects.length === 0 ? (
              <option value="">No authorized projects</option>
            ) : (
              projects.map((proj) => (
                <option key={proj.project_id} value={proj.project_id}>
                  {proj.project_id}
                </option>
              ))
            )}
          </select>

          <button
            type="button"
            onClick={onOpenNewProject}
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 text-xs font-medium text-zinc-200 transition hover:border-zinc-600 hover:bg-zinc-800"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Project</span>
          </button>

          {activeProject && (
            <div
              title="Immutable FrameworkLock (frozen=True)"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-amber-500/25 bg-amber-500/10 px-2.5 text-xs font-medium text-amber-200"
            >
              <Lock className="h-3 w-3 text-amber-400" />
              <span>
                {activeProject.lock.target_framework} ·{" "}
                {activeProject.lock.architecture_pattern} ·{" "}
                {activeProject.lock.language}
              </span>
            </div>
          )}
        </div>

        {/* Right: X-User-Id RBAC Switcher */}
        <div className="flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900/80 px-2.5 py-1">
          <User className="h-3.5 w-3.5 text-zinc-400" />
          <label
            htmlFor="x-user-id-input"
            className="text-[11px] font-medium text-zinc-400"
          >
            X-User-Id:
          </label>
          <input
            id="x-user-id-input"
            type="text"
            value={userId}
            onChange={(e) => onChangeUserId(e.target.value)}
            placeholder="berke"
            spellCheck={false}
            className="w-24 bg-transparent font-mono text-xs text-zinc-100 focus:outline-none"
          />
        </div>
      </div>
    </header>
  );
}
