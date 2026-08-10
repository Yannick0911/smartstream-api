"use client";

import { useState } from "react";
import { toast } from "sonner";
import { createCheckoutSession } from "../../../lib/api";
import { handleApiError } from "../../../lib/errorHandler";

const CheckIcon = () => (
  <svg className="h-5 w-5 text-green-400 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
  </svg>
);

export default function BillingPage() {
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null);

  const handleUpgrade = async (planId: string) => {
    setLoadingPlan(planId);
    try {
      let apiKey = "";
      if (typeof window !== "undefined") {
        const match = document.cookie.match(/(?:^|; )smartstream_api_key=([^;]*)/);
        apiKey = match ? match[1] : "";
      }
      
      if (!apiKey) {
        toast.error("Veuillez générer une clé API avant de souscrire.");
        setLoadingPlan(null);
        return;
      }

      const checkoutUrl = await createCheckoutSession(apiKey, planId);
      toast.info("Redirection vers la passerelle de paiement...");
      // Simulate redirection
      setTimeout(() => {
        window.location.href = checkoutUrl;
      }, 1500);
    } catch (error) {
      handleApiError(error);
      setLoadingPlan(null);
    }
  };

  return (
    <div className="max-w-6xl mx-auto py-8">
      <div className="mb-12 text-center">
        <h1 className="text-3xl font-bold text-white mb-4">Plans et Facturation</h1>
        <p className="text-neutral-400 max-w-2xl mx-auto">
          Passez à la vitesse supérieure. Choisissez le plan adapté au volume d'analyse de votre plateforme vidéo.
        </p>
      </div>

      <div className="grid md:grid-cols-3 gap-8">
        {/* Free Plan */}
        <div className="bg-neutral-900 border border-neutral-800 rounded-2xl p-8 flex flex-col">
          <h2 className="text-xl font-semibold text-white mb-2">Découverte</h2>
          <div className="mb-6">
            <span className="text-4xl font-bold text-white">$0</span>
            <span className="text-neutral-500">/mois</span>
          </div>
          <p className="text-neutral-400 text-sm mb-6 flex-grow">
            Idéal pour tester l'API et valider l'intégration technique.
          </p>
          <ul className="space-y-4 mb-8">
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>5 heures d'analyse incluses</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Moteur Audio & Vision basique</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Support communautaire</span>
            </li>
          </ul>
          <button 
            disabled
            className="w-full bg-neutral-800 text-neutral-400 font-medium py-3 rounded-lg cursor-not-allowed"
          >
            Plan Actuel
          </button>
        </div>

        {/* Individual Plan */}
        <div className="bg-neutral-900 border-2 border-blue-600 rounded-2xl p-8 flex flex-col relative shadow-2xl shadow-blue-900/20">
          <div className="absolute top-0 left-1/2 -translate-x-1/2 -translate-y-1/2 bg-blue-600 text-white text-xs font-bold uppercase tracking-wider py-1 px-3 rounded-full">
            Populaire
          </div>
          <h2 className="text-xl font-semibold text-white mb-2">Individuel</h2>
          <div className="mb-6">
            <span className="text-4xl font-bold text-white">$49</span>
            <span className="text-neutral-500">/mois</span>
          </div>
          <p className="text-neutral-400 text-sm mb-6 flex-grow">
            Pour les créateurs et petites plateformes de VOD indépendantes.
          </p>
          <ul className="space-y-4 mb-8">
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>100 heures d'analyse incluses</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Priorité sur la file d'attente standard</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Support Email garanti (48h)</span>
            </li>
          </ul>
          <button 
            onClick={() => handleUpgrade("individual")}
            disabled={loadingPlan !== null}
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium py-3 rounded-lg transition-colors flex justify-center items-center"
          >
            {loadingPlan === "individual" ? (
              <svg className="animate-spin h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
            ) : "Mettre à niveau"}
          </button>
        </div>

        {/* Growth Plan */}
        <div className="bg-neutral-900 border border-neutral-800 rounded-2xl p-8 flex flex-col">
          <h2 className="text-xl font-semibold text-white mb-2">Croissance</h2>
          <div className="mb-6">
            <span className="text-4xl font-bold text-white">$199</span>
            <span className="text-neutral-500">/mois</span>
          </div>
          <p className="text-neutral-400 text-sm mb-6 flex-grow">
            Pour les catalogues larges nécessitant des performances B2B garanties.
          </p>
          <ul className="space-y-4 mb-8">
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>500 heures d'analyse incluses</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Priorité maximale (File B2B Dédiée)</span>
            </li>
            <li className="flex items-start gap-3 text-neutral-300 text-sm">
              <CheckIcon />
              <span>Webhooks illimités & Support Slack</span>
            </li>
          </ul>
          <button 
            onClick={() => handleUpgrade("growth")}
            disabled={loadingPlan !== null}
            className="w-full bg-white hover:bg-neutral-200 text-black font-medium py-3 rounded-lg transition-colors flex justify-center items-center"
          >
            {loadingPlan === "growth" ? (
              <svg className="animate-spin h-5 w-5 text-black" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
            ) : "Mettre à niveau"}
          </button>
        </div>
      </div>
    </div>
  );
}
