import { useState, type FormEvent } from "react";
import { Lock, X } from "lucide-react";
import type {
  ArchitecturePattern,
  ProjectCreateRequest,
  TargetFramework,
} from "../api/client";

interface NewProjectModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCreate: (payload: ProjectCreateRequest) => Promise<void>;
}

const FRAMEWORK_LANGUAGE_MAP: Record<TargetFramework, string> = {
  FastAPI: "Python",
  "Next.js": "TypeScript",
  "Spring Boot": "Java",
  Express: "JavaScript",
};

const FRAMEWORKS: TargetFramework[] = [
  "FastAPI",
  "Next.js",
  "Spring Boot",
  "Express",
];

const ARCHITECTURES: ArchitecturePattern[] = [
  "Clean Architecture",
  "MVC",
  "Hexagonal",
  "Modular Monolith",
];

export function NewProjectModal({
  isOpen,
  onClose,
  onCreate,
}: NewProjectModalProps) {
  const [projectId, setProjectId] = useState("");
  const [framework, setFramework] = useState<TargetFramework>("FastAPI");
  const [architecture, setArchitecture] =
    useState<ArchitecturePattern>("Clean Architecture");
  const [language, setLanguage] = useState("Python");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleFrameworkChange = (nextFw: TargetFramework) => {
    setFramework(nextFw);
    setLanguage(FRAMEWORK_LANGUAGE_MAP[nextFw]);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleanedId = projectId.trim();
    if (!cleanedId) {
      setError("Project ID is required.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await onCreate({
        project_id: cleanedId,
        target_framework: framework,
        architecture_pattern: architecture,
        language: language.trim() || FRAMEWORK_LANGUAGE_MAP[framework],
      });
      setProjectId("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
          <h2 className="text-base font-semibold text-zinc-100">
            Initialize Sandboxed Project
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="block text-xs font-medium text-zinc-400">
              Project ID (`workspaces/&lt;project_id&gt;/`)
            </label>
            <input
              type="text"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              placeholder="proj-inventory-api"
              pattern="^[a-zA-Z0-9._-]+$"
              title="Alphanumeric, dashes, underscores, or dots only"
              required
              autoFocus
              className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 font-mono text-sm text-zinc-100 placeholder-zinc-600 focus:border-emerald-500/60 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-zinc-400">
                Target Framework
              </label>
              <select
                value={framework}
                onChange={(e) =>
                  handleFrameworkChange(e.target.value as TargetFramework)
                }
                className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500/60 focus:outline-none"
              >
                {FRAMEWORKS.map((fw) => (
                  <option key={fw} value={fw}>
                    {fw}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-400">
                Architecture Pattern
              </label>
              <select
                value={architecture}
                onChange={(e) =>
                  setArchitecture(e.target.value as ArchitecturePattern)
                }
                className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500/60 focus:outline-none"
              >
                {ARCHITECTURES.map((arch) => (
                  <option key={arch} value={arch}>
                    {arch}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-400">
              Primary Language
            </label>
            <input
              type="text"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              required
              className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500/60 focus:outline-none"
            />
          </div>

          <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/25 bg-amber-500/10 p-3 text-xs text-amber-200/90">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Immutable FrameworkLock:</strong> Once initialized, target
              framework, architecture pattern, and language are frozen (`0%`
              architectural drift) and cannot be mutated by downstream agents.
            </span>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <Lock className="h-3.5 w-3.5" />
              <span>{submitting ? "Locking..." : "Lock & Create Project"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
