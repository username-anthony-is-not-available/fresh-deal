import React, { useState } from 'react';
import { ExternalLink, Copy, X, ShoppingBag } from 'lucide-react';
import toast from 'react-hot-toast';
import shoppingListService from '../services/shoppingListService';

const PROVIDERS = [
  { id: 'instacart', label: 'Instacart', desc: 'One-click shopping list transfer' },
  { id: 'pc_express', label: 'PC Express (Maxi / Provigo / Loblaws)', desc: 'Deep-link search & basket transfer' },
  { id: 'voila', label: 'Voilà (IGA)', desc: 'IGA delivery search handoff' },
  { id: 'copyable', label: 'Copy Aisle-Grouped List', desc: 'Plain text clipboard fallback' },
];

const CheckoutHandoffModal = ({ isOpen, onClose, listId, selectedStoreId }) => {
  const [loadingProvider, setLoadingProvider] = useState(null);
  const [result, setResult] = useState(null);

  if (!isOpen) return null;

  const handleGenerate = async (provider) => {
    setLoadingProvider(provider);
    try {
      const data = await shoppingListService.getCheckoutLink(listId, {
        provider,
        store_id: selectedStoreId || undefined,
      });
      setResult(data);
      if (provider === 'copyable' && data.fallback_text && navigator.clipboard) {
        await navigator.clipboard.writeText(data.fallback_text);
        toast.success('Copied aisle-grouped list to clipboard!');
      }
    } catch {
      toast.error('Failed to generate checkout handoff.');
    } finally {
      setLoadingProvider(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-lg w-full border border-gray-200 dark:border-gray-700 overflow-hidden">
        <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShoppingBag className="w-5 h-5 text-primary-600" />
            <h2 className="font-bold text-lg text-gray-900 dark:text-white">Checkout Handoff</h2>
          </div>
          <button type="button" onClick={onClose} className="p-1 text-gray-500 hover:bg-gray-100 rounded-lg">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4 space-y-2.5">
          {PROVIDERS.map((p) => (
            <button
              key={p.id}
              type="button"
              disabled={loadingProvider === p.id}
              onClick={() => handleGenerate(p.id)}
              className="w-full text-left p-3.5 rounded-xl border border-gray-200 dark:border-gray-700 hover:border-primary-500 hover:bg-primary-50/40 dark:hover:bg-primary-900/20 flex items-center justify-between"
            >
              <div>
                <div className="font-semibold text-sm text-gray-900 dark:text-white">{p.label}</div>
                <div className="text-xs text-gray-500">{p.desc}</div>
              </div>
              <span className="text-xs font-semibold text-primary-600">
                {loadingProvider === p.id ? 'Preparing...' : 'Select'}
              </span>
            </button>
          ))}

          {result && (
            <div className="mt-4 p-3 rounded-xl bg-gray-50 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 space-y-2">
              <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-300">
                <span>
                  Ready ({result.line_items_count} items{result.cached ? ' • cached' : ''})
                </span>
                {result.url && (
                  <a
                    href={result.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-bold text-primary-600 hover:underline"
                  >
                    Open Store <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
              <pre className="text-xs bg-white dark:bg-gray-900 p-2 rounded border border-gray-200 dark:border-gray-700 max-h-36 overflow-y-auto whitespace-pre-wrap">
                {result.fallback_text}
              </pre>
              <button
                type="button"
                onClick={async () => {
                  if (navigator.clipboard) {
                    await navigator.clipboard.writeText(result.fallback_text);
                    toast.success('Copied to clipboard!');
                  }
                }}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-700 dark:text-gray-200 hover:text-primary-600"
              >
                <Copy className="w-3.5 h-3.5" /> Copy fallback text
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default CheckoutHandoffModal;
