import React from 'react';
import clsx from 'clsx';
import { TrendingDown, Award } from 'lucide-react';

const SavingsBadge = ({ amount, percentage, totalSavedCents, className }) => {
  if (typeof totalSavedCents === 'number' && totalSavedCents > 0) {
    const dollars = (totalSavedCents / 100).toFixed(2);
    return (
      <span
        data-testid="cumulative-savings-badge"
        className={clsx(
          'inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800',
          className
        )}
      >
        <Award className="w-3.5 h-3.5" />
        <span>Total Saved: ${dollars}</span>
      </span>
    );
  }

  if (!amount && !percentage) return null;

  return (
    <span className={clsx(
      "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-accent-100 dark:bg-accent-900/30 text-accent-600 dark:text-accent-400",
      className
    )}>
      <TrendingDown className="w-3 h-3 mr-1" />
      {amount && <span>Save ${amount.toFixed(2)}</span>}
      {amount && percentage && <span className="mx-1">•</span>}
      {percentage && <span>{percentage}% Off</span>}
    </span>
  );
};

export default SavingsBadge;
