import { useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUpRight, Loader2, Sparkles } from "lucide-react";
import type { ProjectResponse, TargetFramework } from "../api/client";

interface PromptBarProps {
  activeProject: ProjectResponse | null;
  isRunning: boolean;
  onSubmitPrompt: (epicPrompt: string) => Promise<void>;
}

const EXAMPLE_PROMPTS: Record<
  TargetFramework,
  Array<{ label: string; prompt: string }>
> = {
  FastAPI: [
    {
      label: "Task Tracker REST API",
      prompt:
        "Build an in-memory Task Tracker service with POST /tasks (accepting title and completed=False) and GET /tasks returning the list of created tasks.",
    },
    {
      label: "Notes Management API",
      prompt:
        "Build an in-memory Notes API with POST /notes (title and content) returning 201 and GET /notes returning all saved notes.",
    },
  ],
  "Next.js": [
    {
      label: "Developer Portfolio Landing Page",
      prompt:
        "Build a modern personal portfolio website with a hero section, project showcase cards using Tailwind gradients, and an interactive contact form.",
    },
    {
      label: "Air-Gapped AI Studio Dashboard",
      prompt:
        "Build a sleek dark-mode product landing page with a feature grid, pricing tiers, and an interactive newsletter signup form.",
    },
  ],
  "Spring Boot": [
    {
      label: "Order Ledger Service",
      prompt:
        "Design an in-memory Order Ledger service with create and list endpoints adhering to the locked architecture pattern.",
    },
    {
      label: "Inventory Catalog Module",
      prompt:
        "Build a modular Inventory Catalog service tracking SKU, name, and stock quantity in memory.",
    },
  ],
  Express: [
    {
      label: "Bookmark Microservice",
      prompt:
        "Build an in-memory Bookmark REST API with POST /bookmarks and GET /bookmarks endpoints.",
    },
    {
      label: "Incident Status API",
      prompt:
        "Build an Incident Status API allowing creation and listing of active service incidents.",
    },
  ],
};

export function PromptBar({
  activeProject,
  isRunning,
  onSubmitPrompt,
}: PromptBarProps) {
  const [prompt, setPrompt] = useState("");
  const [dispatching, setDispatching] = useState(false);

  const disabled = !activeProject || isRunning || dispatching;
  const chips = activeProject
    ? EXAMPLE_PROMPTS[activeProject.lock.target_framework]
    : [];

  const handleDispatch = async () => {
    const trimmed = prompt.trim();
    if (!trimmed || disabled) return;
    setDispatching(true);
    try {
      await onSubmitPrompt(trimmed);
      setPrompt("");
    } finally {
      setDispatching(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await handleDispatch();
  };

  const handleKeyDown = async (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      await handleDispatch();
    }
  };

  return (
    <section className="mx-auto w-full max-w-3xl">
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-3 shadow-xl transition focus-within:border-zinc-700"
      >
        <textarea
          rows={3}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          placeholder={
            !activeProject
              ? "Initialize or select an authorized project in the top bar to send an Epic..."
              : isRunning
                ? "Multi-agent flow is currently executing..."
                : `Describe an Epic for ${activeProject.project_id} (${activeProject.lock.target_framework} · ${activeProject.lock.architecture_pattern})...`
          }
          className="w-full resize-none bg-transparent px-2 py-1.5 text-sm leading-relaxed text-zinc-100 placeholder-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        />

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800/80 pt-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {chips.map((chip) => (
              <button
                key={chip.label}
                type="button"
                disabled={disabled}
                onClick={() => setPrompt(chip.prompt)}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-950/80 px-2.5 py-1 text-xs text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-200 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Sparkles className="h-3 w-3 text-emerald-400" />
                <span>{chip.label}</span>
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden text-[11px] text-zinc-500 sm:inline">
              ⌘/Ctrl + Enter
            </span>
            <button
              type="submit"
              disabled={disabled || !prompt.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-zinc-800 disabled:text-zinc-500"
            >
              {isRunning || dispatching ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Executing...</span>
                </>
              ) : (
                <>
                  <span>Dispatch to Orchestrator</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </section>
  );
}
