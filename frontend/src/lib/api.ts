const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const REQUEST_TIMEOUT_MS = 15000;

export interface TimestampMarker {
  available: boolean;
  start: number;
  end: number;
  label: string;
}

export interface AnalysisResult {
  video_id: string;
  duration_seconds: number;
  timestamps: {
    skip_intro: TimestampMarker;
    skip_credits: TimestampMarker;
    post_credits_scene: TimestampMarker;
  };
  next_episode_trigger: number;
}

export interface SubmitTaskResponse {
  task_id: string;
  status: string;
}

export type TaskStatusResponse =
  | { status: "in_progress" }
  | { task_id: string; status: "completed"; result: AnalysisResult };

interface ApiErrorBody {
  detail?: string;
  error?: string;
  message?: string;
}

/**
 * Turn a failed response into a message safe to surface in the UI.
 * The backend answers with `detail` (HTTPException) or `error` (global handler),
 * so both shapes are probed before falling back to the bare status code.
 */
async function readErrorMessage(response: Response): Promise<string> {
  if (response.status === 429) {
    return "Trop de requêtes envoyées. Patientez quelques minutes avant de réessayer.";
  }

  try {
    const body = (await response.json()) as ApiErrorBody;
    return body.detail ?? body.error ?? body.message ?? `Erreur ${response.status}`;
  } catch {
    return `Erreur ${response.status}`;
  }
}

/**
 * Single entry point for every backend call: injects the JSON headers, applies a
 * hard timeout so a hung worker cannot freeze the UI, and normalises errors.
 */
async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init.headers },
      // The caller signal (unmount, new run) and the hard timeout must both be
      // able to abort the request, hence the composition instead of a bare timeout.
      signal: init.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
    });
  } catch (cause) {
    if (init.signal?.aborted) {
      throw new Error("Requête annulée.", { cause });
    }
    if (cause instanceof DOMException && cause.name === "TimeoutError") {
      throw new Error("Le serveur ne répond pas. Vérifiez que l'API est démarrée.", { cause });
    }
    throw new Error("Connexion au serveur impossible.", { cause });
  }

  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return (await response.json()) as T;
}

/**
 * Register a new client and obtain its secret API key.
 * The backend rate-limits this route, so callers must reuse the stored key.
 */
export async function generateApiKey(): Promise<string> {
  const data = await requestJson<{ api_key: string }>("/clients/register", { method: "POST" });
  return data.api_key;
}

/**
 * Update the webhook URL for a given API key.
 */
export async function updateWebhook(apiKey: string, webhookUrl: string): Promise<void> {
  await requestJson<unknown>("/clients/webhook", {
    method: "PUT",
    headers: { "X-API-Key": apiKey },
    body: JSON.stringify({ webhook_url: webhookUrl }),
  });
}

/**
 * Create a checkout session for a given plan.
 */
export async function createCheckoutSession(apiKey: string, planId: string): Promise<string> {
  const data = await requestJson<{ checkout_url: string }>("/billing/checkout", {
    method: "POST",
    headers: { "X-API-Key": apiKey },
    body: JSON.stringify({ plan_id: planId }),
  });
  return data.checkout_url;
}

/**
 * Submit a video URL for analysis, optionally with the previous episode so the
 * audio engine can align both fingerprints instead of cold-starting.
 */
export async function submitVideoForAnalysis(
  videoUrl: string,
  apiKey: string,
  previousVideoUrl?: string,
  signal?: AbortSignal,
): Promise<SubmitTaskResponse> {
  const payload: Record<string, string> = {
    video_url: videoUrl,
    video_id: `vid_${Date.now()}`,
  };

  if (previousVideoUrl) {
    payload.previous_video_url = previousVideoUrl;
  }

  return requestJson<SubmitTaskResponse>("/analyze", {
    method: "POST",
    headers: { "X-API-Key": apiKey },
    body: JSON.stringify(payload),
    signal,
  });
}

/**
 * Query the status or result of a submitted analysis task.
 */
export async function checkTaskStatus(
  taskId: string,
  apiKey: string,
  signal?: AbortSignal,
): Promise<TaskStatusResponse> {
  return requestJson<TaskStatusResponse>(`/analyze/${encodeURIComponent(taskId)}`, {
    method: "GET",
    headers: { "X-API-Key": apiKey },
    signal,
  });
}
