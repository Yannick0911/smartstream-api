"use client";

import { useState, useSyncExternalStore } from "react";
import { generateApiKey } from "../../lib/api";
import { toast } from "sonner";
import { readStoredApiKey, storeApiKey, subscribeToApiKey } from "../../lib/apiKey";
import { handleApiError } from "../../lib/errorHandler";

const NO_KEY_PLACEHOLDER = "No key generated yet";

export default function ApiKeyManager() {
  const [isVisible, setIsVisible] = useState(false);
  const [copied, setCopied] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);

  // The cookie is the single source of truth, so a page refresh never looks
  // like key loss and every consumer stays in sync after a regeneration.
  const storedKey = useSyncExternalStore(subscribeToApiKey, readStoredApiKey, () => "");

  const hasKey = storedKey !== "";
  const revealedKey = hasKey ? storedKey : NO_KEY_PLACEHOLDER;
  const displayKey = isVisible ? revealedKey : "sk_prod_" + "*".repeat(20);

  const handleCopy = async () => {
    if (!hasKey) {
      toast.error("Générez d'abord une clé API.");
      return;
    }

    await navigator.clipboard.writeText(storedKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleGenerate = async () => {
    setIsGenerating(true);
    try {
      storeApiKey(await generateApiKey());
      setIsVisible(true);
      toast.success("Clé générée avec succès");
    } catch (error) {
      // Surfaces the real cause, notably the registration rate limit (HTTP 429).
      handleApiError(error);
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6 mb-8">
      <div className="flex items-start justify-between mb-6">
        <div>
          <h2 className="text-xl font-semibold text-white mb-1">API Key</h2>
          <p className="text-neutral-400 text-sm">Your secret key to authenticate requests to the SmartStream API.</p>
        </div>
        <button
          onClick={handleGenerate}
          disabled={isGenerating}
          className="bg-neutral-900 border border-neutral-700 hover:bg-neutral-800 disabled:opacity-50 disabled:cursor-not-allowed text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
        >
          {isGenerating ? "Génération..." : "Generate New Key"}
        </button>
      </div>

      <div className="flex items-center gap-3">
        <div className="flex-1 bg-black border border-neutral-800 rounded-lg flex items-center px-4 py-3 font-mono text-sm text-neutral-300">
          {displayKey}
        </div>
        
        <button 
          onClick={() => setIsVisible(!isVisible)}
          className="p-3 bg-neutral-900 border border-neutral-800 hover:bg-neutral-800 rounded-lg text-neutral-400 hover:text-white transition-colors"
          title={isVisible ? "Hide Key" : "Reveal Key"}
        >
          {isVisible ? (
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.29 3.29m0 0a10.05 10.05 0 015.35-1.583c4.478 0 8.268 2.943 9.542 7a10.02 10.02 0 01-4.132 5.411m0 0l-3.29-3.29" />
            </svg>
          ) : (
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
            </svg>
          )}
        </button>

        <button 
          onClick={handleCopy}
          className="p-3 bg-neutral-900 border border-neutral-800 hover:bg-neutral-800 rounded-lg text-neutral-400 hover:text-white transition-colors relative"
          title="Copy to clipboard"
        >
          {copied ? (
            <svg className="w-5 h-5 text-green-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
          ) : (
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
          )}
        </button>
      </div>
    </div>
  );
}
