import ApiKeyManager from "@/components/dashboard/ApiKeyManager";
import UsageStats from "@/components/dashboard/UsageStats";
import WebhookConfig from "@/components/dashboard/WebhookConfig";

export const metadata = {
  title: "Dashboard | SmartStream API",
  description: "Manage your SmartStream API keys, view usage, and configure webhooks.",
};

export default function DashboardPage() {
  return (
    <div className="w-full">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-white tracking-tight">Overview</h1>
        <p className="text-neutral-400 mt-1">Manage your integration settings and monitor API consumption.</p>
      </div>
      
      <UsageStats />
      <ApiKeyManager />
      <WebhookConfig />
    </div>
  );
}
