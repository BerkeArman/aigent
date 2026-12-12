export type TargetFramework =
  | "FastAPI"
  | "Next.js"
  | "Spring Boot"
  | "Express";

export type ArchitecturePattern =
  | "Clean Architecture"
  | "MVC"
  | "Hexagonal"
  | "Modular Monolith";

export type RunStage =
  | "INIT"
  | "PLANNING"
  | "ARCHITECTING"
  | "CODING"
  | "QA_VERIFYING"
  | "AWAITING_APPROVAL"
  | "APPROVED_MERGED"
  | "REJECTED"
  | "HALTED_CIRCUIT_BREAKER";

export interface FrameworkLock {
  target_framework: TargetFramework;
  architecture_pattern: ArchitecturePattern;
  language: string;
}

export interface HealthResponse {
  status: string;
  ollama_base_url: string;
}

export interface ProjectCreateRequest {
  project_id: string;
  target_framework: TargetFramework;
  architecture_pattern: ArchitecturePattern;
  language: string;
}

export interface ProjectResponse {
  project_id: string;
  lock: FrameworkLock;
  owner_id: string;
}

export interface RunCreateRequest {
  project_id: string;
  epic_prompt: string;
}

export interface RunStatusResponse {
  run_id: string;
  project_id: string;
  user_id: string;
  stage: RunStage;
  lock: FrameworkLock;
  retry_count: number;
  qa_passed: boolean;
  git_branch: string;
  merge_commit: string;
  wbs_summary: string;
  architecture_spec: string;
  qa_report: string;
  pending_diff: string;
  error_trace: string;
  change_summary: string;
}

export interface DecisionRequest {
  action: "approve" | "reject";
  commit_message?: string | null;
}

const API_BASE_URL = (
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
  "http://127.0.0.1:8000/api"
).replace(/\/+$/, "");

export class ApiError extends Error {
  public readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { userId?: string } = {}
): Promise<T> {
  const { userId, headers, ...rest } = options;
  const mergedHeaders: Record<string, string> = {
    Accept: "application/json",
    ...(rest.body ? { "Content-Type": "application/json" } : {}),
    ...(userId !== undefined ? { "X-User-Id": userId } : {}),
    ...((headers as Record<string, string> | undefined) || {}),
  };

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers: mergedHeaders,
    });
  } catch {
    throw new ApiError(
      0,
      `Control Plane unreachable at ${API_BASE_URL}. Ensure FastAPI is running on port 8000.`
    );
  }

  if (!response.ok) {
    let detail = response.statusText || "Request failed";
    try {
      const errBody = (await response.json()) as {
        detail?: string | Array<{ msg?: string }>;
      };
      if (typeof errBody.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail
          .map((item) => item.msg || JSON.stringify(item))
          .join("; ");
      }
    } catch {
      // ignore non-JSON error body
    }

    const prefix =
      response.status === 403
        ? "RBAC Forbidden (403)"
        : response.status === 400
          ? "Bad Request (400)"
          : response.status === 404
            ? "Not Found (404)"
            : response.status === 409
              ? "Conflict (409)"
              : `HTTP ${response.status}`;

    throw new ApiError(response.status, `${prefix}: ${detail}`);
  }

  return (await response.json()) as T;
}

export function checkHealth(userId = "berke"): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", { method: "GET", userId });
}

export function listProjects(userId: string): Promise<ProjectResponse[]> {
  return requestJson<ProjectResponse[]>("/projects", {
    method: "GET",
    userId,
  });
}

export function createProject(
  userId: string,
  payload: ProjectCreateRequest
): Promise<ProjectResponse> {
  return requestJson<ProjectResponse>("/projects", {
    method: "POST",
    userId,
    body: JSON.stringify(payload),
  });
}

export function startRun(
  userId: string,
  payload: RunCreateRequest
): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>("/runs", {
    method: "POST",
    userId,
    body: JSON.stringify(payload),
  });
}

export function getRunStatus(
  userId: string,
  runId: string
): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>(
    `/runs/${encodeURIComponent(runId)}`,
    {
      method: "GET",
      userId,
    }
  );
}

export function submitDecision(
  userId: string,
  runId: string,
  payload: DecisionRequest
): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>(
    `/runs/${encodeURIComponent(runId)}/decision`,
    {
      method: "POST",
      userId,
      body: JSON.stringify(payload),
    }
  );
}
