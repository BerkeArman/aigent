import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, Shield } from "lucide-react";
import {
  checkHealth,
  createProject,
  getRunStatus,
  listProjects,
  startRun,
  submitDecision,
  type ProjectCreateRequest,
  type ProjectResponse,
  type RunStage,
  type RunStatusResponse,
} from "./api/client";
import { ApprovalGateCard } from "./components/ApprovalGateCard";
import { ExecutionPipeline } from "./components/ExecutionPipeline";
import { NewProjectModal } from "./components/NewProjectModal";
import { PromptBar } from "./components/PromptBar";
import { TopBar } from "./components/TopBar";

const POLLING_STAGES = new Set<RunStage>([
  "INIT",
  "PLANNING",
  "ARCHITECTING",
  "CODING",
  "QA_VERIFYING",
]);

export default function App() {
  const [userId, setUserId] = useState("berke");
  const [ollamaOnline, setOllamaOnline] = useState<boolean | null>(null);
  const [ollamaUrl, setOllamaUrl] = useState("http://localhost:11434");

  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string>("");
  const [isNewProjectOpen, setIsNewProjectOpen] = useState(false);

  const [activeRun, setActiveRun] = useState<RunStatusResponse | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const activeProject = useMemo(
    () => projects.find((p) => p.project_id === activeProjectId) || null,
    [projects, activeProjectId]
  );

  const isRunInFlight = activeRun ? POLLING_STAGES.has(activeRun.stage) : false;

  // 1. Poll Control-Plane /api/health
  useEffect(() => {
    let cancelled = false;
    const pollHealth = async () => {
      try {
        const res = await checkHealth(userId.trim() || "berke");
        if (!cancelled) {
          setOllamaOnline(res.status === "ok");
          setOllamaUrl(res.ollama_base_url);
        }
      } catch {
        if (!cancelled) {
          setOllamaOnline(false);
        }
      }
    };
    void pollHealth();
    const timer = window.setInterval(() => void pollHealth(), 15000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [userId]);

  // 2. Load authorized projects on mount & whenever X-User-Id changes
  const refreshProjects = useCallback(async (uid: string) => {
    const trimmed = uid.trim();
    if (!trimmed) {
      setProjects([]);
      setActiveProjectId("");
      return;
    }
    try {
      const list = await listProjects(trimmed);
      setProjects(list);
      setActiveProjectId((prev) => {
        if (prev && list.some((p) => p.project_id === prev)) {
          return prev;
        }
        return list[0]?.project_id || "";
      });
      setErrorBanner(null);
    } catch (err) {
      setProjects([]);
      setActiveProjectId("");
      setErrorBanner(
        err instanceof Error ? err.message : "Failed to load projects."
      );
    }
  }, []);

  useEffect(() => {
    void refreshProjects(userId);
  }, [userId, refreshProjects]);

  // 3. Poll /api/runs/{run_id} every 2s ONLY while run is actively executing
  useEffect(() => {
    if (!activeRun || !POLLING_STAGES.has(activeRun.stage)) {
      return;
    }

    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const updated = await getRunStatus(userId.trim(), activeRun.run_id);
        if (!cancelled) {
          setActiveRun(updated);
          setErrorBanner(null);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorBanner(
            err instanceof Error ? err.message : "Failed to poll run status."
          );
        }
      }
    }, 2000);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeRun, userId]);

  const handleCreateProject = async (payload: ProjectCreateRequest) => {
    const created = await createProject(userId.trim(), payload);
    await refreshProjects(userId);
    setActiveProjectId(created.project_id);
    setActiveRun(null);
    setErrorBanner(null);
  };

  const handleSelectProject = (projectId: string) => {
    setActiveProjectId(projectId);
    if (activeRun && activeRun.project_id !== projectId) {
      setActiveRun(null);
    }
    setErrorBanner(null);
  };

  const handleStartRun = async (epicPrompt: string) => {
    if (!activeProject) return;
    setErrorBanner(null);
    try {
      const started = await startRun(userId.trim(), {
        project_id: activeProject.project_id,
        epic_prompt: epicPrompt,
      });
      setActiveRun(started);
    } catch (err) {
      setErrorBanner(
        err instanceof Error ? err.message : "Failed to launch run."
      );
    }
  };

  const handleDecision = async (
    action: "approve" | "reject",
    commitMessage?: string
  ) => {
    if (!activeRun) return;
    setErrorBanner(null);
    try {
      const decided = await submitDecision(userId.trim(), activeRun.run_id, {
        action,
        commit_message: commitMessage ?? null,
      });
      setActiveRun(decided);
    } catch (err) {
      setErrorBanner(
        err instanceof Error ? err.message : "Failed to submit HITL decision."
      );
    }
  };

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col">
      <TopBar
        ollamaOnline={ollamaOnline}
        ollamaUrl={ollamaUrl}
        projects={projects}
        activeProject={activeProject}
        onSelectProject={handleSelectProject}
        onOpenNewProject={() => setIsNewProjectOpen(true)}
        userId={userId}
        onChangeUserId={setUserId}
      />

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-10">
        {/* Hero Header */}
        <div className="mx-auto max-w-2xl text-center space-y-3">
          <img
            src="/aigent-logo.png"
            alt="AIGENT Emblem"
            className="mx-auto h-20 w-20 rounded-full object-cover ring-2 ring-sky-500/30 shadow-lg shadow-sky-500/15"
          />
          <div className="inline-flex items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900/80 px-3 py-1 text-[11px] font-medium text-zinc-400">
            <Shield className="h-3 w-3 text-emerald-400" />
            <span>
              100% Air-Gapped CrewAI Flow · Immutable Stack Lock · Git Sandboxed
            </span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100 sm:text-3xl">
            What software epic are we shipping locally?
          </h1>
          <p className="text-xs text-zinc-400 sm:text-sm">
            Orchestrator &amp; Architect (`qwen2.5:7b`) + Coding Squad &amp; QA
            (`qwen2.5-coder:7b`) — paused at a mandatory Human-in-the-Loop Git
            approval gate.
          </p>
        </div>

        {/* Error / RBAC Alert Banner */}
        {errorBanner && (
          <div className="mx-auto flex w-full max-w-3xl items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div className="flex-1">{errorBanner}</div>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="text-rose-300/70 hover:text-rose-200"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Flat Prompt Input */}
        <PromptBar
          activeProject={activeProject}
          isRunning={isRunInFlight}
          onSubmitPrompt={handleStartRun}
        />

        {/* Live Execution Stepper & Collapsible Artifacts */}
        {activeRun && <ExecutionPipeline run={activeRun} />}

        {/* HITL Approval Gate & Terminal Outcome Cards */}
        {activeRun && (
          <ApprovalGateCard run={activeRun} onDecision={handleDecision} />
        )}
      </main>

      <NewProjectModal
        isOpen={isNewProjectOpen}
        onClose={() => setIsNewProjectOpen(false)}
        onCreate={handleCreateProject}
      />
    </div>
  );
}
