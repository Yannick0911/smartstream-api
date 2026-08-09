export default function UsageStats() {
  const currentUsage = 85;
  const totalQuota = 100;
  const percentage = Math.round((currentUsage / totalQuota) * 100);

  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-xl p-6 mb-8">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-xl font-semibold text-white mb-1">Monthly Usage</h2>
          <p className="text-neutral-400 text-sm">Processing time consumed in the current billing cycle.</p>
        </div>
        <div className="text-right">
          <span className="text-2xl font-bold text-white">{currentUsage}h</span>
          <span className="text-neutral-500 text-sm ml-1">/ {totalQuota}h</span>
        </div>
      </div>

      <div className="w-full bg-neutral-900 rounded-full h-3 mb-2 overflow-hidden border border-neutral-800">
        <div 
          className="bg-blue-600 h-3 rounded-full transition-all duration-500 ease-out" 
          style={{ width: `${percentage}%` }}
        ></div>
      </div>
      
      <div className="flex justify-between items-center text-xs">
        <span className="text-neutral-500">Reset in 14 days</span>
        <span className={percentage > 80 ? "text-amber-500" : "text-neutral-500"}>
          {percentage}% utilized
        </span>
      </div>
    </div>
  );
}
