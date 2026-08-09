"use client";

import { useState } from "react";

const MOCK_JSON_RESPONSE = {
  api_version: "2026-08",
  video_id: "demo_vid_8f9a2",
  processing_time_seconds: 1.45,
  playback_features: {
    skip_markers: {
      intro: {
        start: 12.5,
        end: 85.0,
        confidence_score: 98.5
      },
      outro: {
        start: 3200.0,
        end: 3310.0,
        confidence_score: 99.1
      }
    },
    transitions: {
      has_post_credits_scene: true,
      post_credits_start: 3350.0
    }
  }
};

export default function DemoWidget() {
  const [videoUrl, setVideoUrl] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "success">("idle");

  const handleAnalyze = () => {
    if (!videoUrl) return;
    setStatus("loading");
    // Simulate network delay and processing
    setTimeout(() => {
      setStatus("success");
    }, 2000);
  };

  return (
    <div className="w-full max-w-2xl mx-auto bg-neutral-900 border border-neutral-800 rounded-xl overflow-hidden shadow-2xl">
      <div className="p-6 border-b border-neutral-800">
        <h3 className="text-xl font-semibold text-white mb-2">Test the API Instantly</h3>
        <p className="text-neutral-400 text-sm mb-4">Paste a video URL to see the skip markers payload generated in real-time.</p>
        
        <div className="flex flex-col sm:flex-row gap-3">
          <input
            type="url"
            value={videoUrl}
            onChange={(e) => setVideoUrl(e.target.value)}
            placeholder="https://example.com/movie.mp4"
            className="flex-1 bg-neutral-950 border border-neutral-700 text-white px-4 py-2 rounded-lg focus:outline-none focus:border-blue-500 transition-colors"
          />
          <button
            onClick={handleAnalyze}
            disabled={status === "loading" || !videoUrl}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-neutral-700 text-white font-medium px-6 py-2 rounded-lg transition-colors flex items-center justify-center min-w-[120px]"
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
      </div>
      
      <div className="bg-neutral-950 p-6">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-mono text-neutral-500">JSON Response</span>
          {status === "success" && <span className="text-xs font-medium text-green-400">200 OK</span>}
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
              <span className="text-neutral-500 font-mono text-xs">Analyzing audio/video tracks...</span>
            </div>
          )}
          {status === "success" && (
            <pre className="font-mono text-sm text-green-300">
              <code>{JSON.stringify(MOCK_JSON_RESPONSE, null, 2)}</code>
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
