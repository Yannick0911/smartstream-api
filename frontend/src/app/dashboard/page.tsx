"use client";

import { useCallback, useEffect, useState } from "react";
import ApiKeyManager from "@/components/dashboard/ApiKeyManager";
import UsageStats from "@/components/dashboard/UsageStats";
import WebhookConfig from "@/components/dashboard/WebhookConfig";
import { getProfileOrNull, type Profile } from "@/lib/api";
import { handleApiError } from "@/lib/errorHandler";

export default function DashboardPage() {
  const [profile, setProfile] = useState<Profile | null>(null);

  const refresh = useCallback(() => {
    getProfileOrNull().then(setProfile, handleApiError);
  }, []);

  useEffect(refresh, [refresh]);

  return (
    <div className="w-full">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white tracking-tight">Overview</h1>
        <p className="text-neutral-400 mt-1">Clé API, consommation et webhook.</p>
      </div>
      <UsageStats profile={profile} />
      <ApiKeyManager keyPrefix={profile?.key_prefix} onChange={refresh} />
      {profile && <WebhookConfig key={profile.key_prefix} initialUrl={profile.webhook_url} />}
    </div>
  );
}
