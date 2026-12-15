"use client";

import { useState } from "react";
import { toast } from "sonner";
import { updateWebhook } from "../../lib/api";
import { handleApiError } from "../../lib/errorHandler";

export default function WebhookConfig({ initialUrl }: { initialUrl: string | null }) {
  const [webhookUrl, setWebhookUrl] = useState(initialUrl ?? "");
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      await updateWebhook(webhookUrl.trim());
      toast.success("Webhook enregistré");
    } catch (error) {
      handleApiError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6">
      <h2 className="text-xl font-semibold text-white mb-1">Webhook</h2>
      <p className="text-neutral-400 text-sm mb-6">
        Chaque fin d&apos;analyse envoie un POST signé : vérifiez l&apos;en-tête{" "}
        <code className="text-neutral-200">X-SmartStream-Signature</code> (
        <code className="text-neutral-200">t=…,v1=HMAC-SHA256(secret, &quot;t.body&quot;)</code>).
      </p>
      <div className="flex flex-col md:flex-row gap-4">
        <input
          type="url"
          value={webhookUrl}
          onChange={(e) => setWebhookUrl(e.target.value)}
          placeholder="https://votre-domaine.com/webhooks/smartstream"
          aria-label="URL du webhook"
          className="flex-1 bg-black border border-neutral-800 text-white px-4 py-2.5 rounded-lg"
        />
        <button
          onClick={save}
          disabled={saving || !webhookUrl.trim()}
          className="bg-blue-600 hover:bg-blue-700 disabled:bg-neutral-700 text-white px-6 py-2.5 rounded-lg text-sm font-medium"
        >
          {saving ? "Enregistrement…" : "Enregistrer"}
        </button>
      </div>
    </div>
  );
}
