import React from 'react';
import { Store, Star, Award } from 'lucide-react';
import { useTranslation } from 'react-i18next';

const StoreComparison = ({
  stores = [],
  preferredStores = [],
  onTogglePreference,
  priceMode = 'shelf',
  onPriceModeChange,
  onCartMatchStore,
}) => {
  const { t } = useTranslation();

  // Support both legacy (`total`) and SAVR-parity (`shelf_total`, `unit_price_total`) shapes
  const getDisplayTotal = (store) => {
    if (typeof store.total === 'number') return store.total;
    return priceMode === 'unit'
      ? Number(store.unit_price_total || 0)
      : Number(store.shelf_total || 0);
  };

  const sortedStores = [...stores].sort((a, b) => getDisplayTotal(a) - getDisplayTotal(b));
  const bestStore = sortedStores[0];
  const bestTotal = bestStore ? getDisplayTotal(bestStore) : 0;

  return (
    <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
      <div className="p-4 bg-gray-50 dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-gray-900 dark:text-white">Store Comparison</h3>
        {onPriceModeChange && (
          <div
            className="inline-flex rounded-lg border border-gray-200 dark:border-gray-700 p-0.5 bg-white dark:bg-gray-900"
            role="group"
            aria-label="Price mode toggle"
          >
            <button
              type="button"
              onClick={() => onPriceModeChange('shelf')}
              className={`px-2.5 py-1 rounded-md text-xs font-semibold ${
                priceMode === 'shelf'
                  ? 'bg-primary-600 text-white'
                  : 'text-gray-600 dark:text-gray-300'
              }`}
            >
              {t('shelf_price', 'Shelf Price')}
            </button>
            <button
              type="button"
              onClick={() => onPriceModeChange('unit')}
              className={`px-2.5 py-1 rounded-md text-xs font-semibold ${
                priceMode === 'unit'
                  ? 'bg-primary-600 text-white'
                  : 'text-gray-600 dark:text-gray-300'
              }`}
            >
              {t('unit_price', 'Unit Price')}
            </button>
          </div>
        )}
      </div>

      <div className="divide-y divide-gray-100 dark:divide-gray-800">
        {sortedStores.map((store, idx) => {
          const storeName = store.name || store.store_name;
          const total = getDisplayTotal(store);
          const isBest = typeof store.is_best === 'boolean' ? store.is_best : idx === 0;
          const diff = total - bestTotal;
          const isPreferred = preferredStores.includes(storeName);

          return (
            <div
              key={store.store_id || storeName}
              onDoubleClick={() => onCartMatchStore && onCartMatchStore(store)}
              className={`p-4 flex items-center justify-between ${
                isBest ? 'bg-emerald-50/40 dark:bg-emerald-950/20' : isPreferred ? 'bg-amber-50/50' : ''
              }`}
            >
              <div className="flex items-center gap-3">
                {onTogglePreference && (
                  <button
                    type="button"
                    onClick={() => onTogglePreference(storeName)}
                    className={`p-1 rounded-full transition-colors ${
                      isPreferred
                        ? 'text-amber-500 hover:bg-amber-100'
                        : 'text-gray-300 hover:bg-gray-100'
                    }`}
                    title={isPreferred ? 'Remove from priority' : 'Prioritize this store'}
                  >
                    <Star className={`w-5 h-5 ${isPreferred ? 'fill-current' : ''}`} />
                  </button>
                )}
                <div className="bg-gray-100 dark:bg-gray-800 p-2 rounded-full">
                  <Store className="w-5 h-5 text-gray-600 dark:text-gray-300" />
                </div>
                <div>
                  <div className="font-medium text-gray-900 dark:text-white flex items-center gap-2">
                    <span>{storeName}</span>
                    {isBest && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-600 text-white">
                        <Award className="w-3 h-3" />
                        {t('best_badge', 'Best')}
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-gray-500">
                    {store.items_count ?? store.matched_count ?? 0} items
                    {typeof store.trip_efficiency === 'number'
                      ? ` • ${store.trip_efficiency}% coverage`
                      : store.missing_count > 0
                      ? ` • ${store.missing_count} missing`
                      : ''}
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className={`font-bold ${isBest ? 'text-primary-600' : 'text-gray-900 dark:text-white'}`}>
                  ${total.toFixed(2)}
                </div>
                {!isBest && diff > 0 && (
                  <div className="text-xs text-red-500">+${diff.toFixed(2)}</div>
                )}
                {isBest && (
                  <div className="text-xs text-green-600 font-medium">Best Price</div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default StoreComparison;
