"use client";

import { useState } from "react";
import { toast } from "sonner";
import { connectWithKey, createAccount, type NewAccount } from "../../lib/api";
import { handleApiError } from "../../lib/errorHandler";

/**
 * Secrets are shown exactly once, right after creation. Afterwards only the key
 * prefix is known to the UI: the key itself sits in an httpOnly cookie.
 */
export default function ApiKeyManager({ keyPrefix, onChange }: { keyPrefix?: string; onChange: () => void }) {
  const [issued, setIssued] = useState<NewAccount | null>(null);
  const [existingKey, setExistingKey] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
      onChange();
    } catch (error) {
      handleApiError(error);
    } finally {
      setBusy(false);
    }
  };

  const create = () =>
    run(async () => {
      setIssued(await createAccount());
      toast.success("Compte créé. Copiez vos secrets maintenant : ils ne seront plus affichés.");
    });

  const connect = () =>
    run(async () => {
      await connectWithKey(existingKey.trim());
      setExistingKey("");
      toast.success("Clé connectée.");
    });

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6 mb-8">
      <h2 className="text-xl font-semibold text-white mb-1">API Key</h2>
      <p className="text-neutral-400 text-sm mb-6">
        {keyPrefix ? (
          <>
            Clé active : <code className="text-neutral-200">{keyPrefix}…</code>
          </>
        ) : (
          "Aucune clé connectée."
        )}
      </p>

      {issued && (
        <div className="mb-6 rounded-lg border border-amber-600/50 bg-amber-950/30 p-4 text-sm font-mono break-all text-amber-100 space-y-2">
          <p className="font-sans text-amber-300">Affiché une seule fois. Stockez ces valeurs côté serveur.</p>
          <p>X-API-Key : {issued.api_key}</p>
          <p>Webhook secret : {issued.webhook_secret}</p>
        </div>
      )}

      <div className="flex flex-col md:flex-row gap-3">
        <button
          onClick={create}
          disabled={busy}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          Créer une nouvelle clé
        </button>
        <input
          type="password"
          autoComplete="off"
          value={existingKey}
          onChange={(e) => setExistingKey(e.target.value)}
          placeholder="ou collez une clé existante (ss_live_…)"
          aria-label="Clé API existante"
          className="flex-1 bg-black border border-neutral-800 text-white px-4 py-2 rounded-lg text-sm"
        />
        <button
          onClick={connect}
          disabled={busy || !existingKey.trim()}
          className="bg-neutral-900 border border-neutral-700 hover:bg-neutral-800 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          Connecter
        </button>
      </div>
    </div>
  );
}
