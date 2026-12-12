import { useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Loader2,
  RotateCcw,
} from "lucide-react";
import type { RunStage, RunStatusResponse } from "../api/client";

interface ExecutionPipelineProps {
  run: RunStatusResponse;
}

const PIPELINE_STEPS: Array<{ stage: RunStage; label: string; agent: string }> =
  [
    { stage: "PLANNING", label: "Planning", agent: "Orchestrator (qwen2.5:7b)" },
    {
      stage: "ARCHITECTING",
      label: "Architecting",
      agent: "Architect (qwen2.5:7b)",
    },
    {
      stage: "CODING",
      label: "Coding",
      agent: "Coding Squad (qwen2.5-coder:7b)",
    },
    {
      stage: "QA_VERIFYING",
      label: "QA Verifying",
      agent: "QA & Review (qwen2.5-coder:7b)",
    },
    {
      stage: "AWAITING_APPROVAL",
      label: "Approval Gate",
      agent: "HITL Governance",
    },
  ];

const STAGE_INDEX: Record<RunStage, number> = {
  INIT: -1,
  PLANNING: 0,
  ARCHITECTING: 1,
  CODING: 2,
  QA_VERIFYING: 3,
  AWAITING_APPROVAL: 4,
  APPROVED_MERGED: 5,
  REJECTED: 5,
  HALTED_CIRCUIT_BREAKER: 3,
};

const IN_FLIGHT_STAGES = new Set<RunStage>([
  "INIT",
  "PLANNING",
  "ARCHITECTING",
  "CODING",
  "QA_VERIFYING",
]);

function ArtifactDrawer({
  title,
  content,
}: {
  title: string;
  content: string;
}) {
  const [open, setOpen] = useState(false);
  if (!content) return null;

  return (
    <div className="rounded-xl border border-zinc-800/80 bg-zinc-950/60">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between px-3.5 py-2 text-left text-xs font-medium text-zinc-300 hover:text-zinc-100"
      >
        <span>{title}</span>
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-zinc-500" />
        )}
      </button>
      {open && (
        <pre className="max-h-60 overflow-auto border-t border-zinc-800/80 px-3.5 py-2.5 font-mono text-[11px] leading-relaxed text-zinc-300 whitespace-pre-wrap">
          {content}
        </pre>
      )}
    </div>
  );
}

export function ExecutionPipeline({ run }: ExecutionPipelineProps) {
  const currentIndex = STAGE_INDEX[run.stage];
  const isInFlight = IN_FLIGHT_STAGES.has(run.stage);
  const isHalted = run.stage === "HALTED_CIRCUIT_BREAKER";

  return (
    <section className="mx-auto w-full max-w-4xl rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5">
      {/* Header Metadata Row */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800/80 pb-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-semibold text-zinc-200">
            {run.run_id}
          </span>
          {run.git_branch && (
            <span className="inline-flex items-center gap-1 rounded-md border border-zinc-700/80 bg-zinc-950 px-2 py-0.5 font-mono text-[11px] text-zinc-300">
              <GitBranch className="h-3 w-3 text-emerald-400" />
              {run.git_branch}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium ${
              run.retry_count >= 3
                ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
                : run.retry_count > 0
                  ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                  : "border-zinc-800 bg-zinc-950 text-zinc-400"
            }`}
          >
            <RotateCcw className="h-3 w-3" />
            Retries: {run.retry_count} / 3
          </span>

          <span className="rounded-md border border-zinc-800 bg-zinc-950 px-2 py-0.5 font-mono text-[11px] text-zinc-300">
            {run.stage}
          </span>
        </div>
      </div>

      {/* Horizontal Stepper */}
      <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-5">
        {PIPELINE_STEPS.map((step, idx) => {
          const isCompleted =
            run.stage === "APPROVED_MERGED" ||
            run.stage === "REJECTED" ||
            idx < currentIndex ||
            (idx === 4 && run.stage === "AWAITING_APPROVAL");
          const isActive = isInFlight && idx === currentIndex;
          const isFailedHere = isHalted && idx === 3;

          return (
            <div
              key={step.stage}
              className={`flex flex-col justify-between rounded-xl border p-3 transition ${
                isFailedHere
                  ? "border-rose-500/40 bg-rose-500/10"
                  : isActive
                    ? "border-emerald-500/50 bg-emerald-500/10"
                    : isCompleted
                      ? "border-zinc-700/80 bg-zinc-900"
                      : "border-zinc-800/60 bg-zinc-950/40 opacity-60"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-zinc-100">
                  {step.label}
                </span>
                {isFailedHere ? (
                  <AlertTriangle className="h-3.5 w-3.5 text-rose-400" />
                ) : isActive ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-400" />
                ) : isCompleted ? (
                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <span className="h-2 w-2 rounded-full bg-zinc-700" />
                )}
              </div>
              <span className="mt-1.5 text-[10px] text-zinc-400">
                {step.agent}
              </span>
            </div>
          );
        })}
      </div>

      {/* Subtle Collapsible Drawers (Closed by default) */}
      {(run.wbs_summary || run.architecture_spec || run.qa_report) && (
        <div className="mt-4 space-y-2">
          <ArtifactDrawer
            title="Work Breakdown Structure (WBS)"
            content={run.wbs_summary}
          />
          <ArtifactDrawer
            title="Architecture Specification"
            content={run.architecture_spec}
          />
          <ArtifactDrawer
            title="QA & Verification Report"
            content={
              run.error_trace
                ? `${run.qa_report}\n\n${run.error_trace}`.trim()
                : run.qa_report
            }
          />
        </div>
      )}
    </section>
  );
}
