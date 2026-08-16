"use client";

import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  checkTaskStatus,
  generateApiKey,
  submitVideoForAnalysis,
  type TaskStatusResponse,
} from "../lib/api";
import { readStoredApiKey, storeApiKey } from "../lib/apiKey";
import { handleApiError } from "../lib/errorHandler";
import { useIsHydrated } from "../lib/useIsHydrated";

type WidgetStatus = "idle" | "loading" | "success" | "error";

const POLL_INTERVAL_MS = 2000;
const MAX_POLL_ATTEMPTS = 120;
const MAX_CONSECUTIVE_POLL_FAILURES = 3;

/**
 * Sleep that resolves early when the run is aborted, so unmounting does not
 * leave a pending timer holding the loop alive for a further interval.
 */
function delay(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

/**
 * Reject anything that is not a plain http(s) URL before it reaches the network.
 * The backend re-validates against SSRF, this is purely to fail fast client-side
 * and to keep javascript: or file: payloads out of the request entirely.
 */
function isSupportedMediaUrl(candidate: string): boolean {
  try {
    const parsed = new URL(candidate.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export default function DemoWidget() {
  const [videoUrl, setVideoUrl] = useState("");
  const [previousVideoUrl, setPreviousVideoUrl] = useState("");
  const [isComparisonMode, setIsComparisonMode] = useState(false);
  const [status, setStatus] = useState<WidgetStatus>("idle");
  const [responseData, setResponseData] = useState<TaskStatusResponse | null>(null);
  const runSession = useRef<AbortController | null>(null);
  const isHydrated = useIsHydrated();

  const stopPolling = () => {
    runSession.current?.abort();
    runSession.current = null;
  };

  useEffect(() => {
    // Without this teardown the poller keeps firing after navigation and writes
    // state into an unmounted component.
    return () => stopPolling();
  }, []);

  /**
   * Reuse the stored key when present. Registration is rate-limited server-side,
   * so minting a fresh key on every run would lock the demo out after 3 attempts.
   */
  const resolveApiKey = async (): Promise<string> => {
    const existing = readStoredApiKey();
    if (existing) {
      return existing;
    }

    const issued = await generateApiKey();
    storeApiKey(issued);
    return issued;
  };

  /**
   * Poll the task until it completes, sequentially rather than on a setInterval:
   * a poll slower than the interval would otherwise stack overlapping requests
   * and consume the attempt budget with queries that never landed.
   */
  const runPolling = async (taskId: string, apiKey: string, signal: AbortSignal): Promise<void> => {
    let consecutiveFailures = 0;

    for (let attempt = 0; attempt < MAX_POLL_ATTEMPTS; attempt += 1) {
      await delay(POLL_INTERVAL_MS, signal);
      if (signal.aborted) {
        return;
      }

      try {
        const poll = await checkTaskStatus(taskId, apiKey, signal);
        consecutiveFailures = 0;
        setResponseData(poll);

        if (poll.status === "completed") {
          setStatus("success");
          return;
        }
      } catch (error) {
        if (signal.aborted) {
          return;
        }

        // A worker restart or a dropped packet must not sink a four-minute job,
        // so only a sustained streak of failures is treated as terminal.
        consecutiveFailures += 1;
        if (consecutiveFailures >= MAX_CONSECUTIVE_POLL_FAILURES) {
          setStatus("error");
          handleApiError(error);
          return;
        }
      }
    }

    setStatus("error");
    toast.error("L'analyse dépasse le délai d'attente. Le worker est-il démarré ?");
  };

  const handleAnalyze = async () => {
    if (!isSupportedMediaUrl(videoUrl)) {
      toast.error("Renseignez une URL http(s) valide pour l'épisode courant.");
      return;
    }

    if (isComparisonMode && !isSupportedMediaUrl(previousVideoUrl)) {
      toast.error("Renseignez une URL http(s) valide pour l'épisode précédent.");
      return;
    }

    stopPolling();
    const session = new AbortController();
    runSession.current = session;

    setStatus("loading");
    setResponseData(null);

    try {
      const apiKey = await resolveApiKey();
      const previous = isComparisonMode ? previousVideoUrl.trim() : undefined;
      const submission = await submitVideoForAnalysis(
        videoUrl.trim(),
        apiKey,
        previous,
        session.signal,
      );

      if (!submission.task_id) {
        setStatus("error");
        toast.error("Le serveur n'a retourné aucun identifiant de tâche.");
        return;
      }

      await runPolling(submission.task_id, apiKey, session.signal);
    } catch (error) {
      if (session.signal.aborted) {
        return;
      }
      setStatus("error");
      handleApiError(error);
    }
  };

  const loadSampleVideo = () => {
    setVideoUrl("https://test-video.smartstream.api/sample.mp4");
    if (isComparisonMode) {
      setPreviousVideoUrl("https://test-video.smartstream.api/sample_prev.mp4");
    }
  };

  if (!isHydrated) {
    return (
      <div className="w-full max-w-2xl mx-auto bg-neutral-900 border border-neutral-800 rounded-xl p-6 h-[450px] animate-pulse" />
    );
  }

  const isBusy = status === "loading";

  return (
    <div className="w-full max-w-2xl mx-auto bg-neutral-900 border border-neutral-800 rounded-xl overflow-hidden shadow-2xl">
      <div className="p-6 border-b border-neutral-800">
        <h3 className="text-xl font-semibold text-white mb-2">Test the API Instantly</h3>
        <p className="text-neutral-400 text-sm mb-4">Paste a video URL to see the skip markers payload generated in real-time.</p>

        <div className="flex items-center gap-2 mb-4">
          <input
            type="checkbox"
            id="comparisonMode"
            checked={isComparisonMode}
            onChange={(e) => setIsComparisonMode(e.target.checked)}
            className="w-4 h-4 text-blue-600 bg-neutral-950 border-neutral-700 rounded focus:ring-blue-500 focus:ring-2"
          />
          <label htmlFor="comparisonMode" className="text-sm font-medium text-neutral-300">
            Mode Comparaison (Recommandé pour les nouvelles séries)
          </label>
        </div>

        <div className="flex flex-col gap-3 mb-3">
          <input
            type="url"
            inputMode="url"
            value={videoUrl}
            onChange={(e) => setVideoUrl(e.target.value)}
            placeholder="Épisode courant (https://example.com/movie.mp4)"
            className="w-full bg-neutral-950 border border-neutral-700 text-white px-4 py-2 rounded-lg focus:outline-none focus:border-blue-500 transition-colors"
          />

          {isComparisonMode && (
            <input
              type="url"
              inputMode="url"
              value={previousVideoUrl}
              onChange={(e) => setPreviousVideoUrl(e.target.value)}
              placeholder="Épisode précédent (pour le Cold Start)"
              className="w-full bg-neutral-950 border border-neutral-700 text-white px-4 py-2 rounded-lg focus:outline-none focus:border-blue-500 transition-colors"
            />
          )}

          <button
            onClick={handleAnalyze}
            disabled={isBusy || !videoUrl || (isComparisonMode && !previousVideoUrl)}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-neutral-700 text-white font-medium px-6 py-2 rounded-lg transition-colors flex items-center justify-center min-w-[120px] self-end"
          >
            {isBusy ? (
              <svg className="animate-spin h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
            ) : (
              "Analyze"
            )}
          </button>
        </div>

        <button
          onClick={loadSampleVideo}
          className="text-sm text-blue-400 hover:text-blue-300 transition-colors"
        >
          Essayer avec des vidéos d&apos;exemple
        </button>
      </div>

      <div className="bg-neutral-950 p-6">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-mono text-neutral-500">JSON Response</span>
          {status === "success" && <span className="text-xs font-medium text-green-400">200 OK</span>}
          {status === "error" && <span className="text-xs font-medium text-red-400">Échec</span>}
        </div>
        <div className="h-64 overflow-y-auto bg-black rounded-lg border border-neutral-800 p-4">
          {status === "idle" && (
            <div className="h-full flex items-center justify-center text-neutral-600 font-mono text-sm">
              Waiting for input...
            </div>
          )}
          {status === "error" && (
            <div className="h-full flex items-center justify-center text-red-400/80 font-mono text-sm text-center px-4">
              L&apos;analyse a échoué. Consultez la notification pour le détail.
            </div>
          )}
          {isBusy && (
            <div className="h-full flex flex-col items-center justify-center space-y-3">
              <div className="w-48 h-2 bg-neutral-800 rounded overflow-hidden">
                <div className="h-full bg-blue-500 animate-pulse w-full"></div>
              </div>
              <span className="text-neutral-500 font-mono text-xs">
                {responseData ? "Analyse en cours sur le worker..." : "Sending to backend..."}
              </span>
            </div>
          )}
          {status === "success" && responseData && (
            <pre className="font-mono text-sm text-green-300">
              <code>{JSON.stringify(responseData, null, 2)}</code>
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
