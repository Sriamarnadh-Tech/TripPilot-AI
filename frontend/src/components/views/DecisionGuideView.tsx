import React, { useState } from 'react';
import { Check, Scale } from 'lucide-react';
import { formatMoney } from '../../data/travelData';
import { CurrencyCode, DecisionOption } from '../../types/travel';

interface DecisionGuideViewProps {
  options: DecisionOption[];
  currency: CurrencyCode;
  onApplyChoice: (option: DecisionOption) => void;
}

export const DecisionGuideView: React.FC<DecisionGuideViewProps> = ({
  options,
  currency,
  onApplyChoice,
}) => {
  const [selectedIds, setSelectedIds] = useState<Record<string, string>>({
    'Local Transit Mode': 'dec-cab',
    'Neighborhood Base': 'dec-stay-old',
  });

  const topics = Array.from(new Set(options.map((o) => o.topic)));

  const handleSelect = (option: DecisionOption) => {
    setSelectedIds((prev) => ({ ...prev, [option.topic]: option.id }));
    onApplyChoice(option);
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400">
            <Scale className="h-5 w-5" />
          </span>
          <div>
            <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
              Travel Decision Guide
            </h1>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Compare concrete cost, transit time, and comfort trade-offs before locking your itinerary.
            </p>
          </div>
        </div>
      </section>

      {topics.map((topic) => {
        const topicOptions = options.filter((o) => o.topic === topic);
        return (
          <section key={topic} className="space-y-3">
            <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
              {topic}
            </h2>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {topicOptions.map((option) => {
                const isSelected = selectedIds[topic] === option.id;
                return (
                  <article
                    key={option.id}
                    className={`flex flex-col justify-between rounded-2xl border bg-white p-5 transition-colors dark:bg-slate-900 ${
                      isSelected
                        ? 'border-teal-600 dark:border-teal-500'
                        : 'border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="text-xs text-slate-500 dark:text-slate-400">
                            {option.comfortLevel}
                            {option.recommended ? ' · Recommended' : ''}
                          </p>
                          <h3 className="mt-1 font-display text-base font-bold text-slate-900 dark:text-white">
                            {option.title}
                          </h3>
                          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                            {option.subtitle}
                          </p>
                        </div>
                        <span className="font-mono-num text-base font-bold text-slate-900 dark:text-white">
                          {formatMoney(option.costInr, currency)}
                        </span>
                      </div>

                      <div className="mt-4 space-y-2 border-t border-slate-200 pt-3 text-xs dark:border-slate-800">
                        <p className="font-medium text-teal-700 dark:text-teal-400">
                          {option.timeImpact}
                        </p>
                        <p className="leading-relaxed text-slate-600 dark:text-slate-300">
                          {option.tradeOff}
                        </p>
                      </div>
                    </div>

                    <div className="mt-5">
                      <button
                        type="button"
                        onClick={() => handleSelect(option)}
                        className={`inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-lg text-xs font-semibold transition-colors ${
                          isSelected
                            ? 'bg-emerald-700 text-white dark:bg-emerald-600'
                            : 'border border-slate-200 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700'
                        }`}
                      >
                        {isSelected && <Check className="h-3.5 w-3.5" />}
                        <span>
                          {isSelected ? 'Applied to Active Trip' : 'Apply This Choice'}
                        </span>
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
};
