"use client";

import { useState, useEffect } from "react";
import { submitVideoForAnalysis, generateApiKey, checkTaskStatus } from "../lib/api";
import { handleApiError } from "../lib/errorHandler";

export default function DemoWidget() {
  const [mounted, setMounted] = useState(false);
  const [videoUrl, setVideoUrl] = useState("");
  const [previousVideoUrl, setPreviousVideoUrl] = useState("");
  const [isComparisonMode, setIsComparisonMode] = useState(false);
  const [status, setStatus] = useState<"idle" | "loading" | "success">("idle");
  const [responseData, setResponseData] = useState<any>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  const handleAnalyze = async () => {
    if (!videoUrl) return;
    setStatus("loading");
    setResponseData(null);
    try {
      const apiKey = await generateApiKey();
      const prevUrl = isComparisonMode ? previousVideoUrl : undefined;
      const initialResp = await submitVideoForAnalysis(videoUrl, apiKey, prevUrl);
      setResponseData(initialResp);
      
      const taskId = initialResp.task_id;
      if (taskId) {
        // Poll for task completion up to 120 attempts (4 minutes at 2s interval)
        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          try {
            const resultResp = await checkTaskStatus(taskId, apiKey);
            if (resultResp.status === "completed") {
              setResponseData(resultResp);
              clearInterval(interval);
              setStatus("success");
            } else if (attempts >= 120) {
              clearInterval(interval);
              setStatus("success"); // or error
            } else {
              setResponseData(resultResp); // show in_progress
            }
          } catch (err) {
            clearInterval(interval);
            setStatus("idle");
            handleApiError(err);
          }
        }, 2000);
      } else {
        setStatus("success");
      }
    } catch (error) {
      setStatus("idle");
      handleApiError(error);
    }
  };

  const loadSampleVideo = () => {
    setVideoUrl("https://test-video.smartstream.api/sample.mp4");
    if (isComparisonMode) {
      setPreviousVideoUrl("https://test-video.smartstream.api/sample_prev.mp4");
    }
  };

  if (!mounted) {
    return (
      <div className="w-full max-w-2xl mx-auto bg-neutral-900 border border-neutral-800 rounded-xl p-6 h-[450px] animate-pulse" />
    );
  }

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
            type="text"
            value={videoUrl}
            onChange={(e) => setVideoUrl(e.target.value)}
            placeholder="Épisode courant (https://example.com/movie.mp4)"
            className="w-full bg-neutral-950 border border-neutral-700 text-white px-4 py-2 rounded-lg focus:outline-none focus:border-blue-500 transition-colors"
          />
          
          {isComparisonMode && (
            <input
              type="text"
              value={previousVideoUrl}
              onChange={(e) => setPreviousVideoUrl(e.target.value)}
              placeholder="Épisode précédent (pour le Cold Start)"
              className="w-full bg-neutral-950 border border-neutral-700 text-white px-4 py-2 rounded-lg focus:outline-none focus:border-blue-500 transition-colors"
            />
          )}

          <button
            onClick={handleAnalyze}
            disabled={status === "loading" || !videoUrl || (isComparisonMode && !previousVideoUrl)}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-neutral-700 text-white font-medium px-6 py-2 rounded-lg transition-colors flex items-center justify-center min-w-[120px] self-end"
          >
            {status === "loading" ? (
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
          Essayer avec des vidéos d'exemple
        </button>
      </div>
      
      <div className="bg-neutral-950 p-6">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-mono text-neutral-500">JSON Response</span>
          {status === "success" && <span className="text-xs font-medium text-green-400">202 Accepted</span>}
        </div>
        <div className="h-64 overflow-y-auto bg-black rounded-lg border border-neutral-800 p-4">
          {status === "idle" && (
            <div className="h-full flex items-center justify-center text-neutral-600 font-mono text-sm">
              Waiting for input...
            </div>
          )}
          {status === "loading" && (
            <div className="h-full flex flex-col items-center justify-center space-y-3">
              <div className="w-48 h-2 bg-neutral-800 rounded overflow-hidden">
                <div className="h-full bg-blue-500 animate-pulse w-full"></div>
              </div>
              <span className="text-neutral-500 font-mono text-xs">Sending to backend...</span>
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
