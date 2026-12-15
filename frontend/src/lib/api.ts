/**
 * Browser-side client. Every call goes to our own Next.js routes (same origin):
 * the API key lives in an httpOnly cookie and is attached server-side, never here.
 */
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

export type TaskStatusResponse =
  | { task_id: string; status: "queued" | "in_progress" }
  | { task_id: string; status: "completed"; result: AnalysisResult }
  | { task_id: string; status: "failed"; error: string };

export interface Profile {
  plan: string;
  hours_used: number;
  quota_hours: number | null;
  webhook_url: string | null;
  key_prefix: string;
}

export interface NewAccount {
  api_key: string;
  webhook_secret: string;
  client_id: number;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function readErrorMessage(response: Response): Promise<string> {
  if (response.status === 429) {
    return "Trop de requêtes. Patientez quelques minutes avant de réessayer.";
  }
  try {
    const body = (await response.json()) as { detail?: unknown; error?: string };
    return typeof body.detail === "string" ? body.detail : (body.error ?? `Erreur ${response.status}`);
  } catch {
    return `Erreur ${response.status}`;
  }
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init.headers },
      signal: init.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
    });
  } catch (cause) {
    if (init.signal?.aborted) {
      throw new Error("Requête annulée.", { cause });
    }
    throw new Error("Le serveur ne répond pas. Vérifiez que l'API est démarrée.", { cause });
  }
  if (!response.ok) {
    throw new ApiError(await readErrorMessage(response), response.status);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

/** Creates an account; the returned secrets are displayed once and never retrievable again. */
export const createAccount = () => requestJson<NewAccount>("/api/session", { method: "POST", body: "{}" });

export const connectWithKey = (apiKey: string) =>
  requestJson<unknown>("/api/session", { method: "POST", body: JSON.stringify({ api_key: apiKey }) });

export const getProfile = () => requestJson<Profile>("/api/v1/clients/me");

/** Returns the profile, or null when no session exists yet. */
export async function getProfileOrNull(): Promise<Profile | null> {
  try {
    return await getProfile();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return null;
    }
    throw error;
  }
}

export const updateWebhook = (webhookUrl: string) =>
  requestJson<unknown>("/api/v1/clients/webhook", { method: "PUT", body: JSON.stringify({ webhook_url: webhookUrl }) });

export function submitVideoForAnalysis(videoUrl: string, previousVideoUrl?: string, signal?: AbortSignal) {
  const payload: Record<string, string> = { video_url: videoUrl, video_id: `demo_${Date.now()}` };
  if (previousVideoUrl) {
    payload.previous_video_url = previousVideoUrl;
  }
  return requestJson<{ task_id: string; status: string }>("/api/v1/analyze", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export const checkTaskStatus = (taskId: string, signal?: AbortSignal) =>
  requestJson<TaskStatusResponse>(`/api/v1/analyze/${encodeURIComponent(taskId)}`, { signal });
