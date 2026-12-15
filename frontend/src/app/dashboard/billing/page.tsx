/** Quotas mirror PLAN_QUOTA_HOURS in the backend. Online payment is not wired yet: no fake checkout. */
const PLANS = [
  { name: "Découverte", price: "$0", hours: "5 h d'analyse", desc: "Tester l'API et valider l'intégration." },
  { name: "Individuel", price: "$49", hours: "100 h / mois", desc: "Créateurs et petites plateformes VOD." },
  { name: "Croissance", price: "$199", hours: "500 h / mois", desc: "Catalogues larges, file prioritaire." },
];

export default function BillingPage() {
  return (
    <div className="max-w-6xl mx-auto py-8">
      <div className="mb-12 text-center">
        <h1 className="text-3xl font-bold text-white mb-4">Plans et facturation</h1>
        <p className="text-neutral-400 max-w-2xl mx-auto">
          La facturation se base sur la durée réelle des médias analysés. Le paiement en ligne arrive bientôt.
        </p>
      </div>
      <div className="grid md:grid-cols-3 gap-8">
        {PLANS.map((plan) => (
          <div key={plan.name} className="bg-neutral-900 border border-neutral-800 rounded-2xl p-8 flex flex-col">
            <h2 className="text-xl font-semibold text-white mb-2">{plan.name}</h2>
            <p className="mb-2">
              <span className="text-4xl font-bold text-white">{plan.price}</span>
              <span className="text-neutral-500">/mois</span>
            </p>
            <p className="text-sm text-neutral-300 mb-4">{plan.hours}</p>
            <p className="text-neutral-400 text-sm mb-8 flex-grow">{plan.desc}</p>
            <button disabled className="w-full bg-neutral-800 text-neutral-400 font-medium py-3 rounded-lg cursor-not-allowed">
              Bientôt disponible
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
