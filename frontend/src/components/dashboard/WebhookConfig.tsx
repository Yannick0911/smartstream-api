"use client";

import { useState } from "react";
import { updateWebhook } from "../../lib/api";
import { toast } from "sonner";
import { handleApiError } from "../../lib/errorHandler";

export default function WebhookConfig() {
  const [webhookUrl, setWebhookUrl] = useState("https://api.example-streaming.com/webhooks/smartstream");
  const [status, setStatus] = useState<"idle" | "loading" | "success">("idle");

  const handleSave = async () => {
    setStatus("loading");
    
    let apiKey = "";
    if (typeof window !== "undefined") {
      const match = document.cookie.match(/(?:^|; )smartstream_api_key=([^;]*)/);
      apiKey = match ? match[1] : "";
    }
    
    if (!apiKey) {
      toast.error("Veuillez d'abord générer une clé API.");
      setStatus("idle");
      return;
    }

    try {
      await updateWebhook(apiKey, webhookUrl);
      setStatus("success");
      toast.success("Webhook sauvegardé");
      setTimeout(() => setStatus("idle"), 3000);
    } catch (error) {
      setStatus("idle");
      handleApiError(error);
    }
  };

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6">
      <div className="mb-6">
        <h2 className="text-xl font-semibold text-white mb-1">Webhook Configuration</h2>
        <p className="text-neutral-400 text-sm">We will send a POST request with the AnalysisResponse payload to this URL when a processing task completes.</p>
      </div>

      <div className="flex flex-col md:flex-row gap-4 items-start md:items-center">
        <div className="flex-1 w-full relative">
          <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
            <svg className="h-5 w-5 text-neutral-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
            </svg>
          </div>
          <input
            type="url"
            value={webhookUrl}
            onChange={(e) => setWebhookUrl(e.target.value)}
            placeholder="https://your-domain.com/webhook"
            className="w-full bg-black border border-neutral-800 text-white pl-10 pr-4 py-2.5 rounded-lg focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-colors"
          />
        </div>
        
        <button
          onClick={handleSave}
          disabled={status === "loading" || !webhookUrl}
          className="bg-blue-600 hover:bg-blue-700 disabled:bg-neutral-700 text-white px-6 py-2.5 rounded-lg text-sm font-medium transition-colors flex items-center justify-center min-w-[120px]"
        >
          {status === "loading" ? (
            <svg className="animate-spin h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
          ) : status === "success" ? (
            <span className="flex items-center gap-1">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
              Saved
            </span>
          ) : (
            "Save Changes"
          )}
        </button>
      </div>
    </div>
  );
}
