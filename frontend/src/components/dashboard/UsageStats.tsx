import type { Profile } from "../../lib/api";

export default function UsageStats({ profile }: { profile: Profile | null }) {
  if (!profile) {
    return null;
  }
  const quota = profile.quota_hours;
  const percentage = quota ? Math.min(100, Math.round((profile.hours_used / quota) * 100)) : 0;

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6 mb-8">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-xl font-semibold text-white mb-1">Consommation</h2>
          <p className="text-neutral-400 text-sm">Heures de média analysées (plan {profile.plan}).</p>
        </div>
        <div className="text-right">
          <span className="text-2xl font-bold text-white">{profile.hours_used.toFixed(2)}h</span>
          <span className="text-neutral-500 text-sm ml-1">/ {quota === null ? "∞" : `${quota}h`}</span>
        </div>
      </div>
      {quota !== null && (
        <div
          className="w-full bg-neutral-900 rounded-full h-3 overflow-hidden border border-neutral-800"
          role="progressbar"
          aria-valuenow={percentage}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className={`h-3 rounded-full ${percentage > 80 ? "bg-amber-500" : "bg-blue-600"}`}
            style={{ width: `${percentage}%` }}
          />
        </div>
      )}
    </div>
  );
}
