import React from 'react';
import { TrendingDown, Award, Store, RefreshCw, Flag } from 'lucide-react';
import { useTranslation } from 'react-i18next';

const IngredientPriceComparison = ({
  detailedComparison,
  allStores: providedStores,
  projectedSavings,
  // SAVR-parity comparison matrix props
  savrComparison,
  priceMode = 'shelf',
  onPriceModeChange,
  onSwapSku,
  onCartMatch,
  onReportIssue,
}) => {
  const { t } = useTranslation();

  // SAVR-Parity Rich Comparison Matrix Mode
  if (savrComparison && savrComparison.stores && savrComparison.stores.length > 0) {
    const stores = savrComparison.stores;
    const items = savrComparison.items || [];

    return (
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm overflow-hidden border border-gray-200 dark:border-gray-700">
        <div className="p-4 bg-gray-50 dark:bg-gray-850 border-b border-gray-200 dark:border-gray-700 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Store className="w-5 h-5 text-primary-600 dark:text-primary-400" />
            <h3 className="font-bold text-gray-900 dark:text-white text-base">
              Side-by-Side Store Price Comparison
            </h3>
          </div>
          {onPriceModeChange && (
            <div className="inline-flex rounded-lg border border-gray-200 dark:border-gray-700 p-0.5 bg-white dark:bg-gray-900">
              <button
                type="button"
                onClick={() => onPriceModeChange('shelf')}
                className={`px-3 py-1 rounded-md text-xs font-semibold ${
                  priceMode === 'shelf' ? 'bg-primary-600 text-white' : 'text-gray-600 dark:text-gray-300'
                }`}
              >
                {t('shelf_price', 'Shelf Price')}
              </button>
              <button
                type="button"
                onClick={() => onPriceModeChange('unit')}
                className={`px-3 py-1 rounded-md text-xs font-semibold ${
                  priceMode === 'unit' ? 'bg-primary-600 text-white' : 'text-gray-600 dark:text-gray-300'
                }`}
              >
                {t('unit_price', 'Unit Price')}
              </button>
            </div>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700 text-sm">
            <thead className="bg-gray-100/70 dark:bg-gray-800/80">
              <tr>
                <th className="px-4 py-3 text-left font-semibold text-gray-600 dark:text-gray-300">Item</th>
                {stores.map((st) => (
                  <th key={st.store_id} className="px-4 py-3 text-left font-semibold text-gray-600 dark:text-gray-300 min-w-[190px]">
                    <div className="flex items-center justify-between gap-2">
                      <span>{st.store_name}</span>
                      {st.is_best && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-600 text-white">
                          <Award className="w-3 h-3" />
                          {t('best_badge', 'Best')}
                        </span>
                      )}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {items.map((item) => (
                <tr key={item.list_item_id} className="hover:bg-gray-50/60 dark:hover:bg-gray-750">
                  <td className="px-4 py-3 align-top">
                    <div className="font-medium text-gray-900 dark:text-gray-100">{item.raw_text}</div>
                    <div className="text-xs text-gray-500">
                      {item.quantity} {item.unit} • {item.aisle_category}
                    </div>
                  </td>
                  {stores.map((st) => {
                    const matchObj = item.matches_by_store?.[String(st.store_id)] || item.matches_by_store?.[st.store_id];
                    const rec = matchObj?.recommended;
                    const alts = matchObj?.alternatives || [];
                    const allOptions = rec ? [rec, ...alts] : alts;
                    const activeDealId = matchObj?.selected_deal_id || rec?.deal_id;
                    const displayPrice =
                      priceMode === 'unit' && rec?.unit_price_per_100 != null
                        ? rec.unit_price_per_100
                        : rec?.price;

                    return (
                      <td
                        key={st.store_id}
                        className="px-4 py-3 align-top"
                        onDoubleClick={() => rec && onCartMatch && onCartMatch(st.store_id, item.list_item_id, rec.deal_id)}
                      >
                        {rec ? (
                          <div className="space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-gray-900 dark:text-white">
                                ${Number(displayPrice || 0).toFixed(2)}
                                {priceMode === 'unit' && rec.unit_price_per_100 != null && (
                                  <span className="text-[10px] font-normal text-gray-500 ml-1">
                                    /{rec.package_size_unit === 'ea' ? 'ea' : `100${rec.package_size_unit || 'g'}`}
                                  </span>
                                )}
                              </span>
                              <div className="flex items-center gap-1">
                                {onCartMatch && (
                                  <button
                                    type="button"
                                    onClick={() => onCartMatch(st.store_id, item.list_item_id, rec.deal_id)}
                                    title={t('cart_match', 'Cart Match')}
                                    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-semibold bg-primary-50 text-primary-700 hover:bg-primary-100"
                                  >
                                    <RefreshCw className="w-3 h-3" />
                                    {t('cart_match', 'Cart Match')}
                                  </button>
                                )}
                                {onReportIssue && (
                                  <button
                                    type="button"
                                    onClick={() => onReportIssue(rec.deal_id, item.list_item_id)}
                                    title={t('report_issue', 'Report Issue')}
                                    aria-label={t('report_issue', 'Report Issue')}
                                    className="p-1 rounded text-gray-400 hover:text-red-600 hover:bg-red-50"
                                  >
                                    <Flag className="w-3.5 h-3.5" />
                                  </button>
                                )}
                              </div>
                            </div>

                            {allOptions.length > 1 && onSwapSku ? (
                              <select
                                aria-label={`Swap SKU for ${item.raw_text} at ${st.store_name}`}
                                value={activeDealId || ''}
                                onChange={(e) =>
                                  onSwapSku(item.list_item_id, st.store_id, Number(e.target.value))
                                }
                                className="w-full text-xs rounded border border-gray-300 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-200 px-2 py-1"
                              >
                                {allOptions.map((opt) => (
                                  <option key={opt.deal_id} value={opt.deal_id}>
                                    {opt.name} (${opt.price.toFixed(2)})
                                  </option>
                                ))}
                              </select>
                            ) : (
                              <div className="text-xs text-gray-600 dark:text-gray-300 truncate max-w-[190px]">
                                {rec.name}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="text-xs italic text-gray-400">N/A</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
            <tfoot className="bg-gray-50 dark:bg-gray-850 font-bold border-t-2 border-gray-200 dark:border-gray-700">
              <tr>
                <td className="px-4 py-3 text-gray-900 dark:text-white">
                  {priceMode === 'unit' ? 'Normalized Unit Total' : 'Basket Total'}
                </td>
                {stores.map((st) => {
                  const tot = priceMode === 'unit' ? st.unit_price_total : st.shelf_total;
                  return (
                    <td key={st.store_id} className="px-4 py-3">
                      <span className={st.is_best ? 'text-emerald-700 dark:text-emerald-400 font-extrabold' : 'text-gray-900 dark:text-white'}>
                        ${Number(tot || 0).toFixed(2)}
                      </span>
                    </td>
                  );
                })}
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    );
  }

  if (!detailedComparison || (Array.isArray(detailedComparison) && detailedComparison.length === 0) || (typeof detailedComparison === 'object' && Object.keys(detailedComparison).length === 0)) {
    return (
      <div className="text-gray-500 italic p-6 text-center bg-gray-50 dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700">
        No detailed ingredient price comparison available for this basket.
      </div>
    );
  }

  let items = [];
  let detectedStores = new Set();

  if (Array.isArray(detailedComparison)) {
    items = detailedComparison.map(entry => {
      const prices = entry.prices || {};
      Object.keys(prices).forEach(s => detectedStores.add(s));
      let minPrice = Infinity;
      Object.values(prices).forEach(p => {
        if (typeof p === 'number' && p < minPrice) minPrice = p;
      });
      return {
        ingredient: entry.ingredient || entry.name || 'Item',
        quantity: entry.quantity || entry.qty || 1,
        unit: entry.unit || 'unit',
        prices,
        minPrice: minPrice === Infinity ? null : minPrice,
      };
    });
  } else {
    items = Object.entries(detailedComparison).map(([ingredient, details]) => {
      let minPrice = Infinity;
      const prices = {};
      Object.entries(details).forEach(([key, val]) => {
        if (['quantity', 'unit', 'qty'].includes(key)) return;
        detectedStores.add(key);
        if (typeof val === 'number') {
          prices[key] = val;
          if (val < minPrice) minPrice = val;
        } else if (val && typeof val.price === 'number') {
          prices[key] = val.price;
          if (val.price < minPrice) minPrice = val.price;
        }
      });
      return {
        ingredient,
        quantity: details.quantity || details.qty || 1,
        unit: details.unit || 'unit',
        prices,
        minPrice: minPrice === Infinity ? null : minPrice,
      };
    });
  }

  const stores = (providedStores && providedStores.length > 0) ? providedStores : Array.from(detectedStores);

  const storeTotals = {};
  stores.forEach(s => {
    let total = 0;
    let count = 0;
    items.forEach(itm => {
      const p = itm.prices[s];
      if (typeof p === 'number') {
        total += p;
        count += 1;
      }
    });
    storeTotals[s] = { total: roundVal(total), count };
  });

  function roundVal(v) {
    return Math.round(v * 100) / 100;
  }

  let cheapestStore = null;
  let minBasketTotal = Infinity;
  stores.forEach(s => {
    if (storeTotals[s].count === items.length && storeTotals[s].total < minBasketTotal) {
      minBasketTotal = storeTotals[s].total;
      cheapestStore = s;
    }
  });

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm overflow-hidden border border-gray-200 dark:border-gray-700 transition-colors">
      <div className="p-4 bg-gray-50 dark:bg-gray-850 border-b border-gray-200 dark:border-gray-700 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Store className="w-5 h-5 text-primary-600 dark:text-primary-400" />
          <h3 className="font-bold text-gray-900 dark:text-white text-base">
            Side-by-Side Store Price Comparison
          </h3>
        </div>
        {projectedSavings && (
          <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 px-3 py-1.5 rounded-full border border-emerald-200 dark:border-emerald-800">
            <TrendingDown className="w-4 h-4" />
            <span>Projected Savings vs Regular: <strong>${projectedSavings.toFixed ? projectedSavings.toFixed(2) : projectedSavings}</strong></span>
          </div>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700 text-sm">
          <thead className="bg-gray-100/70 dark:bg-gray-800/80">
            <tr>
              <th scope="col" className="px-5 py-3 text-left font-semibold text-gray-600 dark:text-gray-300">
                Ingredient
              </th>
              <th scope="col" className="px-5 py-3 text-left font-semibold text-gray-600 dark:text-gray-300">
                Qty / Unit
              </th>
              {stores.map(storeName => (
                <th key={storeName} scope="col" className="px-5 py-3 text-right font-semibold text-gray-600 dark:text-gray-300">
                  <div className="flex items-center justify-end gap-1">
                    {storeName === cheapestStore && (
                      <Award className="w-4 h-4 text-emerald-600 dark:text-emerald-400" title="Lowest overall basket" />
                    )}
                    <span>{storeName}</span>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
            {items.map(item => (
              <tr key={item.ingredient} className="hover:bg-gray-50/60 dark:hover:bg-gray-750 transition-colors">
                <td className="px-5 py-3 font-medium text-gray-900 dark:text-gray-100">{item.ingredient}</td>
                <td className="px-5 py-3 text-gray-500 dark:text-gray-400">{`${item.quantity} ${item.unit}`}</td>
                {stores.map(storeName => {
                  const price = item.prices[storeName];
                  const isMinPrice = price !== null && typeof price === 'number' && price === item.minPrice;
                  return (
                    <td key={storeName} className="px-5 py-3 text-right whitespace-nowrap">
                      {price !== null && typeof price === 'number' ? (
                        <span className={isMinPrice ? 'font-bold text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 px-2 py-0.5 rounded border border-emerald-200 dark:border-emerald-800' : 'text-gray-700 dark:text-gray-300'}>
                          ${price.toFixed(2)}
                        </span>
                      ) : (
                        <span className="text-gray-400 dark:text-gray-500 italic text-xs">N/A</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
          <tfoot className="bg-gray-50 dark:bg-gray-850 font-bold border-t-2 border-gray-200 dark:border-gray-700">
            <tr>
              <td colSpan={2} className="px-5 py-3 text-gray-900 dark:text-white">
                Basket Subtotal
              </td>
              {stores.map(s => {
                const isBest = s === cheapestStore;
                const tot = storeTotals[s]?.total;
                return (
                  <td key={s} className="px-5 py-3 text-right whitespace-nowrap">
                    <span className={isBest ? 'text-emerald-700 dark:text-emerald-400 font-extrabold' : 'text-gray-900 dark:text-gray-100'}>
                      ${tot !== undefined ? tot.toFixed(2) : '0.00'}
                    </span>
                  </td>
                );
              })}
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
};

export default IngredientPriceComparison;
