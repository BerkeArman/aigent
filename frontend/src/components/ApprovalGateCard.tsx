import { useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  GitBranch,
  GitMerge,
  Loader2,
  ShieldAlert,
  Trash2,
  XCircle,
} from "lucide-react";
import type { RunStatusResponse } from "../api/client";

interface ApprovalGateCardProps {
  run: RunStatusResponse;
  onDecision: (
    action: "approve" | "reject",
    commitMessage?: string
  ) => Promise<void>;
}

function UnifiedDiffViewer({ diff }: { diff: string }) {
  if (!diff.trim()) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 font-mono text-xs text-zinc-500">
        No unified diff lines generated.
      </div>
    );
  }

  const lines = diff.split("\n");
  return (
    <div className="max-h-[420px] overflow-auto rounded-xl border border-zinc-800 bg-zinc-950 font-mono text-xs leading-5">
      {lines.map((line, index) => {
        let rowStyle = "text-zinc-300";
        if (
          line.startsWith("diff --git") ||
          line.startsWith("index ") ||
          line.startsWith("--- ") ||
          line.startsWith("+++ ")
        ) {
          rowStyle = "bg-zinc-900/90 font-semibold text-sky-300";
        } else if (line.startsWith("@@")) {
          rowStyle = "bg-indigo-950/40 text-indigo-300";
        } else if (line.startsWith("+")) {
          rowStyle = "bg-emerald-950/45 text-emerald-300";
        } else if (line.startsWith("-")) {
          rowStyle = "bg-rose-950/45 text-rose-300";
        }

        return (
          <div
            key={index}
            className={`flex px-3 py-0.5 whitespace-pre ${rowStyle}`}
          >
            <span className="mr-3 w-8 shrink-0 select-none text-right text-[10px] text-zinc-600">
              {index + 1}
            </span>
            <span>{line || " "}</span>
          </div>
        );
      })}
    </div>
  );
}

export function ApprovalGateCard({ run, onDecision }: ApprovalGateCardProps) {
  const [commitMessage, setCommitMessage] = useState("");
  const [submittingAction, setSubmittingAction] = useState<
    "approve" | "reject" | null
  >(null);

  const triggerDecision = async (action: "approve" | "reject") => {
    setSubmittingAction(action);
    try {
      await onDecision(action, commitMessage.trim() || undefined);
    } finally {
      setSubmittingAction(null);
    }
  };

  // Terminal State 1: APPROVED_MERGED
  if (run.stage === "APPROVED_MERGED") {
    return (
      <section className="mx-auto w-full max-w-4xl rounded-2xl border border-emerald-500/35 bg-emerald-500/10 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <GitMerge className="h-5 w-5 text-emerald-400" />
            <div>
              <h3 className="text-sm font-semibold text-emerald-200">
                Approved & Merged into `main`
              </h3>
              <p className="mt-0.5 text-xs text-emerald-200/80">
                Feature branch `{run.git_branch || `aigent/${run.run_id}`}` was
                merged (`--no-ff`) and deleted. Ephemeral sprint state
                (`pending_diff`, `error_trace`) has been auto-wiped.
              </p>
            </div>
          </div>
          {run.merge_commit && (
            <span
              title={run.merge_commit}
              className="rounded-lg border border-emerald-500/30 bg-zinc-950/80 px-3 py-1 font-mono text-xs text-emerald-300"
            >
              commit {run.merge_commit.slice(0, 10)}
            </span>
          )}
        </div>
      </section>
    );
  }

  // Terminal State 2: REJECTED
  if (run.stage === "REJECTED") {
    return (
      <section className="mx-auto w-full max-w-4xl rounded-2xl border border-zinc-700 bg-zinc-900/70 p-5">
        <div className="flex items-center gap-3">
          <XCircle className="h-5 w-5 text-zinc-400" />
          <div>
            <h3 className="text-sm font-semibold text-zinc-200">
              Changes Rejected & Rolled Back
            </h3>
            <p className="mt-0.5 text-xs text-zinc-400">
              Isolated branch `{run.git_branch || `aigent/${run.run_id}`}` was
              discarded, ephemeral sprint memory was wiped, and `main` remains
              completely untouched.
            </p>
          </div>
        </div>
      </section>
    );
  }

  // Terminal State 3: HALTED_CIRCUIT_BREAKER
  if (run.stage === "HALTED_CIRCUIT_BREAKER") {
    return (
      <section className="mx-auto w-full max-w-4xl rounded-2xl border border-rose-500/40 bg-rose-950/20 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <AlertOctagon className="h-5 w-5 text-rose-400" />
            <div>
              <h3 className="text-sm font-semibold text-rose-200">
                Circuit Breaker Tripped ({run.retry_count} / 3 Failed QA
                Attempts)
              </h3>
              <p className="text-xs text-rose-300/80">
                Execution halted cleanly to prevent infinite loops. `main` has
                not been modified.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={submittingAction !== null}
            onClick={() => triggerDecision("reject")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
          >
            {submittingAction === "reject" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Trash2 className="h-3.5 w-3.5" />
            )}
            <span>Discard Failed Branch</span>
          </button>
        </div>

        {run.error_trace && (
          <pre className="max-h-72 overflow-auto rounded-xl border border-rose-500/30 bg-zinc-950 p-3.5 font-mono text-xs leading-relaxed text-rose-200 whitespace-pre-wrap">
            {run.error_trace}
          </pre>
        )}
      </section>
    );
  }

  // Interactive HITL Pause State: AWAITING_APPROVAL
  if (run.stage !== "AWAITING_APPROVAL") {
    return null;
  }

  return (
    <section className="mx-auto w-full max-w-4xl rounded-2xl border border-emerald-500/35 bg-zinc-900/80 p-5 shadow-2xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              QA Passed
            </span>
            <span className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-950 px-2 py-0.5 font-mono text-xs text-zinc-300">
              <GitBranch className="h-3 w-3 text-emerald-400" />
              {run.git_branch || `aigent/${run.run_id}`}
            </span>
            <span className="text-xs text-zinc-400">
              Paused at Human-in-the-Loop Gate (`main` untouched)
            </span>
          </div>
          {run.qa_report && (
            <p className="text-xs text-zinc-300">{run.qa_report}</p>
          )}
        </div>

        <div className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/25 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-200">
          <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
          <span>Requires ADMIN Approval</span>
        </div>
      </div>

      {/* Unified Git Diff */}
      <div>
        <div className="mb-1.5 flex items-center justify-between">
          <span className="text-xs font-medium text-zinc-400">
            Unified Git Diff (`git diff --cached main`)
          </span>
        </div>
        <UnifiedDiffViewer diff={run.pending_diff} />
      </div>

      {/* Commit Message + Approve / Reject Actions */}
      <div className="flex flex-col gap-3 border-t border-zinc-800 pt-4 sm:flex-row sm:items-center">
        <input
          type="text"
          value={commitMessage}
          onChange={(e) => setCommitMessage(e.target.value)}
          placeholder={`Optional commit message (default: feat(${run.project_id}): ...)`}
          className="flex-1 rounded-xl border border-zinc-800 bg-zinc-950 px-3.5 py-2 font-mono text-xs text-zinc-100 placeholder-zinc-500 focus:border-emerald-500/60 focus:outline-none"
        />

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={submittingAction !== null}
            onClick={() => triggerDecision("reject")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-zinc-300 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-200 disabled:opacity-50"
          >
            {submittingAction === "reject" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <XCircle className="h-3.5 w-3.5" />
            )}
            <span>Reject & Rollback</span>
          </button>

          <button
            type="button"
            disabled={submittingAction !== null}
            onClick={() => triggerDecision("approve")}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            {submittingAction === "approve" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <GitMerge className="h-3.5 w-3.5" />
            )}
            <span>Approve & Merge to `main`</span>
          </button>
        </div>
      </div>
    </section>
  );
}
