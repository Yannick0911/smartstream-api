import DemoWidget from "@/components/DemoWidget";

export default function Home() {
  return (
    <div className="min-h-screen bg-black text-white font-sans selection:bg-blue-600 selection:text-white">
      {/* Navigation */}
      <nav className="border-b border-neutral-800 bg-black/50 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <span className="font-bold text-xl tracking-tight">SmartStream API</span>
          </div>
          <div className="hidden md:flex items-center gap-6 text-sm font-medium text-neutral-400">
            <a href="#demo" className="hover:text-white transition-colors">Interactive Demo</a>
            <a href="#pricing" className="hover:text-white transition-colors">Pricing</a>
            <a href="/dashboard" className="bg-white text-black px-4 py-2 rounded-md hover:bg-neutral-200 transition-colors">Get API Key</a>
          </div>
        </div>
      </nav>

      <main>
        {/* Hero Section */}
        <section className="pt-24 pb-16 px-6 max-w-7xl mx-auto text-center">
          <h1 className="text-5xl md:text-7xl font-extrabold tracking-tight mb-6 text-white">
            Automate Video Intelligence.<br />Reduce Subscriber Churn.
          </h1>
          <p className="text-lg md:text-xl text-neutral-400 max-w-3xl mx-auto mb-10 leading-relaxed">
            A CPU-only API that detects intro and end-credits markers from your HLS streams and delivers them by signed webhook. Give your platform a premium &ldquo;Skip Intro&rdquo; UX without manual tagging.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <a href="#demo" className="bg-blue-600 text-white px-8 py-3 rounded-lg font-medium hover:bg-blue-700 transition-colors flex items-center gap-2">
              Try the Demo
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 14l-7 7m0 0l-7-7m7 7V3" />
              </svg>
            </a>
            <a href="https://github.com/Yannick0911/smartstream-api#api" className="bg-neutral-900 border border-neutral-700 text-white px-8 py-3 rounded-lg font-medium hover:bg-neutral-800 transition-colors">
              Read Documentation
            </a>
          </div>
        </section>

        {/* Demo Section */}
        <section id="demo" className="py-20 px-6 bg-neutral-950 border-y border-neutral-900">
          <div className="max-w-7xl mx-auto">
            <div className="text-center mb-12">
              <h2 className="text-3xl font-bold mb-4 text-white">Experience the API</h2>
              <p className="text-neutral-400">See our zero-code payload generation in action.</p>
            </div>
            <DemoWidget />
          </div>
        </section>

        {/* Pricing Section */}
        <section id="pricing" className="py-24 px-6 bg-neutral-950 border-t border-neutral-900">
          <div className="max-w-7xl mx-auto">
            <div className="text-center mb-16">
              <h2 className="text-3xl font-bold mb-4">Simple, Scalable Pricing</h2>
              <p className="text-neutral-400">Billed on the real duration of the media you analyze.</p>
            </div>
            
            <div className="grid md:grid-cols-3 gap-8 max-w-5xl mx-auto">
              {[
                { name: "Free", price: "$0", calls: "5 hours of media", desc: "Validate the integration end to end." },
                { name: "Individual", price: "$49", calls: "100 hours / month", desc: "Creators and indie VOD platforms.", highlight: true },
                { name: "Growth", price: "$199", calls: "500 hours / month", desc: "Large catalogs with priority queueing." }
              ].map((plan, i) => (
                <div key={i} className={`p-8 rounded-2xl border ${plan.highlight ? 'border-blue-500 bg-blue-900/10' : 'border-neutral-800 bg-neutral-900'} flex flex-col`}>
                  <h3 className="text-lg font-semibold mb-2">{plan.name}</h3>
                  <div className="text-4xl font-bold mb-2">{plan.price}</div>
                  <div className="text-sm text-neutral-400 mb-6">{plan.calls}</div>
                  <p className="text-neutral-400 text-sm mb-8 flex-1">{plan.desc}</p>
                  <button className={`w-full py-2 rounded-lg font-medium transition-colors ${plan.highlight ? 'bg-blue-600 hover:bg-blue-700 text-white' : 'bg-neutral-800 hover:bg-neutral-700 text-white'}`}>
                    Choose {plan.name}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-neutral-900 py-12 px-6">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between text-sm text-neutral-500">
          <div>&copy; 2026 SmartStream API. All rights reserved.</div>
        </div>
      </footer>
    </div>
  );
}
