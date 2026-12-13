import React, { useState, useEffect, useCallback } from 'react';
import {
  Share2,
  TrendingDown,
  MapPin,
  DollarSign,
  ListCollapse,
  Zap,
  Store,
  ShoppingBag,
  Sparkles,
  CheckCircle2,
  Plus,
  Check,
  Award,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import api from '../services/api';
import shoppingListService from '../services/shoppingListService';
import { useAuth } from '../context/AuthContext';
import StoreComparison from '../components/StoreComparison';
import IngredientPriceComparison from '../components/IngredientPriceComparison';
import StoreSelectorModal from '../components/StoreSelectorModal';
import CheckoutHandoffModal from '../components/CheckoutHandoffModal';
import ShareListModal from '../components/ShareListModal';
import AssistantDrawer from '../components/AssistantDrawer';

const ShoppingListPage = () => {
  const { t, i18n } = useTranslation();
  const auth = useAuth() || {};
  const isGuest = auth.isGuest ?? !auth.user;
  const inviteToken =
    typeof window !== 'undefined'
      ? window.location.pathname.match(/\/list\/join\/([^/]+)/)?.[1] || null
      : null;
  const requestedListId =
    typeof window !== 'undefined'
      ? new URLSearchParams(window.location.search).get('listId')
      : null;

  // Legacy meal-plan optimizer state
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [strategy, setStrategy] = useState('min_cost');
  const [showDetailed, setShowDetailed] = useState(false);
  const userId = localStorage.getItem('user_id') || 1;
  const [checkedItems, setCheckedItems] = useState({});
  const storageKey = `checked_items_${userId}`;
  const [preferredStores, setPreferredStores] = useState(() => {
    const saved = localStorage.getItem(`preferred_stores_${userId}`);
    return saved ? JSON.parse(saved) : [];
  });

  // SAVR-Parity named list & live comparison state
  const [mode, setMode] = useState(requestedListId || inviteToken ? 'savr' : 'optimize');
  const [inStoreMode, setInStoreMode] = useState(false);
  const [showCheckedCollapsed, setShowCheckedCollapsed] = useState(false);
  const [lists, setLists] = useState([]);
  const [activeList, setActiveList] = useState(null);
  const [savrComparison, setSavrComparison] = useState(null);
  const [priceMode, setPriceMode] = useState('shelf');
  const [nearbyStores, setNearbyStores] = useState([]);
  const [storeModalOpen, setStoreModalOpen] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [newItemText, setNewItemText] = useState('');

  useEffect(() => {
    const saved = localStorage.getItem(storageKey);
    if (saved) {
      try {
        setCheckedItems(JSON.parse(saved));
      } catch (e) {
        console.error('Failed to parse checked items', e);
      }
    }
  }, [storageKey]);

  const loadSavrListData = useCallback(
    async (targetId = null) => {
      try {
        const allLists = await shoppingListService.getLists();
        const arr = Array.isArray(allLists) ? allLists : [];
        setLists(arr);
        const chosen =
          arr.find((l) => String(l.id) === String(targetId || requestedListId)) || arr[0] || null;
        setActiveList(chosen);
        if (chosen) {
          const cmp = await shoppingListService.compareList(chosen.id, {
            priceMode,
            storeIds: chosen.selected_store_ids || [],
          });
          setSavrComparison(cmp);
        } else {
          setSavrComparison(null);
        }
      } catch (e) {
        console.error('Failed to load SAVR shopping lists', e);
      }
    },
    [requestedListId, priceMode]
  );

  // Handle shared list invite link
  useEffect(() => {
    if (!inviteToken) return;
    setMode('savr');
    setLoading(true);
    shoppingListService
      .joinSharedList(inviteToken)
      .then((res) => {
        toast.success(`Joined "${res.name}"!`);
        return loadSavrListData(res.list_id);
      })
      .catch(() => {
        toast.error('Please sign in to join this shared list.');
        setShareOpen(true);
      })
      .finally(() => setLoading(false));
  }, [inviteToken, loadSavrListData]);

  // Initial load for legacy optimizer or SAVR named list
  useEffect(() => {
    if (inviteToken) return;
    if (mode === 'savr') {
      setLoading(true);
      loadSavrListData(requestedListId).finally(() => setLoading(false));
      return;
    }

    const fetchList = async () => {
      setLoading(true);
      try {
        let url = `/shopping/optimize?user_id=${userId}&strategy=${strategy}`;
        if (preferredStores.length > 0) {
          preferredStores.forEach((s) => {
            url += `&preferred_stores=${encodeURIComponent(s)}`;
          });
        }
        const result = await api.get(url);
        setData(result);
      } catch (e) {
        console.error('Failed to fetch shopping list', e);
      } finally {
        setLoading(false);
      }
    };
    fetchList();
  }, [mode, userId, strategy, preferredStores, inviteToken, requestedListId, loadSavrListData]);

  // Real-time SSE sync for active SAVR list
  useEffect(() => {
    if (mode !== 'savr' || !activeList?.id || typeof EventSource === 'undefined') return undefined;
    let es;
    try {
      es = new EventSource(shoppingListService.getEventsUrl(activeList.id));
      const refreshHandler = () => {
        loadSavrListData(activeList.id);
      };
      es.addEventListener('item_added', refreshHandler);
      es.addEventListener('item_updated', refreshHandler);
      es.addEventListener('item_checked', refreshHandler);
      es.addEventListener('item_deleted', refreshHandler);
      es.addEventListener('list_updated', refreshHandler);
    } catch {
      // Ignore EventSource errors in unsupported environments
    }
    return () => {
      if (es) es.close();
    };
  }, [mode, activeList?.id, loadSavrListData]);

  const toggleItem = (storeName, itemName) => {
    const key = `${storeName}-${itemName}`;
    setCheckedItems((prev) => {
      const newChecked = {
        ...prev,
        [key]: !prev[key],
      };
      localStorage.setItem(storageKey, JSON.stringify(newChecked));
      return newChecked;
    });
  };

  const toggleSavrItemChecked = async (item) => {
    if (!activeList) return;
    const nextChecked = !item.is_checked;
    // Offline-first optimistic update
    const offlineKey = `savr_checked_${activeList.id}`;
    const savedMap = JSON.parse(localStorage.getItem(offlineKey) || '{}');
    savedMap[item.id] = nextChecked;
    localStorage.setItem(offlineKey, JSON.stringify(savedMap));

    setActiveList((prev) => ({
      ...prev,
      items: prev.items.map((it) => (it.id === item.id ? { ...it, is_checked: nextChecked } : it)),
    }));
    try {
      await shoppingListService.updateItem(activeList.id, item.id, { is_checked: nextChecked });
    } catch {
      toast.error('Saved offline; will sync when online.');
    }
  };

  const toggleStorePreference = (storeName) => {
    setPreferredStores((prev) => {
      const updated = prev.includes(storeName)
        ? prev.filter((s) => s !== storeName)
        : [...prev, storeName];
      localStorage.setItem(`preferred_stores_${userId}`, JSON.stringify(updated));
      return updated;
    });
  };

  const groupByCategory = (items, keyField = 'category') => {
    return items.reduce((groups, item) => {
      const category = item[keyField] || 'Grocery';
      if (!groups[category]) groups[category] = [];
      groups[category].push(item);
      return groups;
    }, {});
  };

  const handleOpenStoreSelector = async () => {
    if (nearbyStores.length === 0) {
      const s = await shoppingListService.getNearbyStores().catch(() => []);
      setNearbyStores(Array.isArray(s) ? s : []);
    }
    setStoreModalOpen(true);
  };

  const handleCreateNamedList = async () => {
    const name = window.prompt('List name:', 'Weekly Groceries');
    if (!name) return;
    try {
      const created = await shoppingListService.createList({ name });
      setMode('savr');
      await loadSavrListData(created.id);
    } catch (err) {
      if (err?.response?.status === 403) {
        setShareOpen(true);
      } else {
        toast.error('Failed to create list.');
      }
    }
  };

  const handleAddSavrItem = async (e) => {
    e.preventDefault();
    if (!newItemText.trim() || !activeList) return;
    try {
      await shoppingListService.addItems(activeList.id, { raw_text: newItemText });
      setNewItemText('');
      await loadSavrListData(activeList.id);
    } catch {
      toast.error('Could not add item.');
    }
  };

  const handleCompleteTrip = async () => {
    if (!activeList || !savrComparison) return;
    const chosenStoreId =
      savrComparison.best_store_id || savrComparison.stores?.[0]?.store_id;
    if (!chosenStoreId) return;
    try {
      const res = await shoppingListService.completeTrip(activeList.id, {
        chosen_store_id: chosenStoreId,
        comparison_baseline: 'average',
      });
      toast.success(
        `Trip logged! Saved $${Number(res?.ledger_entry?.saved_amount || 0).toFixed(2)} (Total: $${Number(res?.total_saved_dollars || 0).toFixed(2)})`
      );
    } catch {
      toast.error('Could not record trip savings.');
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-gray-500">Optimizing your shopping list...</div>;
  }

  // SAVR Multi-Store Comparison & In-Store Mode View
  if (mode === 'savr') {
    const items = activeList?.items || [];
    const uncheckedItems = items.filter((i) => !i.is_checked);
    const checkedSavrItems = items.filter((i) => i.is_checked);
    const aisleGroups = groupByCategory(
      inStoreMode ? uncheckedItems : items,
      'aisle_category'
    );

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
              {activeList?.name || t('shopping_list', 'Shopping List')}
            </h1>
            {lists.length > 0 && (
              <select
                value={activeList?.id || ''}
                onChange={(e) => loadSavrListData(Number(e.target.value))}
                className="border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white rounded-lg px-3 py-1.5 text-sm"
              >
                {lists.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={handleCreateNamedList}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> New List
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setInStoreMode((v) => !v)}
              className={`px-3 py-2 rounded-lg text-xs font-bold border ${
                inStoreMode
                  ? 'bg-emerald-600 text-white border-emerald-600'
                  : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-200 border-gray-300 dark:border-gray-600'
              }`}
            >
              {t('in_store_mode', 'In-Store Mode')}
            </button>
            <button
              type="button"
              onClick={handleOpenStoreSelector}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold bg-white dark:bg-gray-800"
            >
              <Store className="w-4 h-4 text-primary-600" />
              {t('select_stores', 'Select Stores')}
            </button>
            <button
              type="button"
              onClick={() => setAssistantOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold bg-white dark:bg-gray-800"
            >
              <Sparkles className="w-4 h-4 text-primary-600" />
              {t('ai_assistant', 'AI List Assistant')}
            </button>
            {activeList && (
              <>
                <button
                  type="button"
                  onClick={() => setCheckoutOpen(true)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                >
                  <ShoppingBag className="w-4 h-4" />
                  {t('checkout_handoff', 'Checkout Handoff')}
                </button>
                <button
                  type="button"
                  onClick={() => setShareOpen(true)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold"
                >
                  <Share2 className="w-4 h-4" />
                  {t('share_list', 'Share List')}
                </button>
                <button
                  type="button"
                  onClick={handleCompleteTrip}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary-600 text-white text-xs font-semibold hover:bg-primary-700"
                >
                  <Award className="w-4 h-4" />
                  {t('complete_trip', 'Complete Trip')}
                </button>
              </>
            )}
            <button
              type="button"
              onClick={() => setMode('optimize')}
              className="px-3 py-2 rounded-lg text-xs font-medium text-gray-500 hover:bg-gray-100"
            >
              Meal Plan View
            </button>
          </div>
        </div>

        {activeList && (
          <form onSubmit={handleAddSavrItem} className="flex gap-2">
            <input
              type="text"
              value={newItemText}
              onChange={(e) => setNewItemText(e.target.value)}
              placeholder="Add item (e.g. 2 L milk, 500 g pasta)..."
              className="flex-1 px-3 py-2 rounded-xl border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white text-sm"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-primary-600 text-white text-sm font-semibold hover:bg-primary-700"
            >
              Add
            </button>
          </form>
        )}

        {!activeList ? (
          <div className="p-8 bg-white dark:bg-gray-900 rounded-2xl border border-dashed border-gray-300 text-center space-y-3">
            <p className="text-gray-600 dark:text-gray-300">
              No custom comparison list yet. Create one to compare prices across up to 5 stores!
            </p>
            <button
              type="button"
              onClick={handleCreateNamedList}
              className="px-5 py-2.5 rounded-xl bg-primary-600 text-white text-sm font-bold"
            >
              Create Shopping List
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 space-y-6">
              {/* Aisle-Grouped Checklist (enhanced in In-Store Mode) */}
              <div
                data-testid={inStoreMode ? 'in-store-checklist' : 'standard-checklist'}
                className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden"
              >
                {Object.entries(aisleGroups).map(([aisle, aisleItems]) => (
                  <div key={aisle} className="border-b last:border-b-0 border-gray-100 dark:border-gray-800">
                    <div className="bg-gray-50 dark:bg-gray-800 px-4 py-2 text-xs font-bold uppercase tracking-wider text-gray-500">
                      {aisle} ({aisleItems.length})
                    </div>
                    <div className="divide-y divide-gray-100 dark:divide-gray-800">
                      {aisleItems.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => toggleSavrItemChecked(item)}
                          className={`w-full text-left flex items-center gap-4 transition-colors hover:bg-gray-50 dark:hover:bg-gray-800 ${
                            inStoreMode ? 'p-5 min-h-[64px]' : 'p-3.5'
                          } ${item.is_checked ? 'opacity-50 line-through' : ''}`}
                        >
                          <span
                            className={`flex items-center justify-center rounded-lg border ${
                              inStoreMode ? 'w-8 h-8' : 'w-5 h-5'
                            } ${
                              item.is_checked
                                ? 'bg-emerald-600 border-emerald-600 text-white'
                                : 'border-gray-300 dark:border-gray-600'
                            }`}
                          >
                            {item.is_checked && <Check className="w-4 h-4" />}
                          </span>
                          <div className="flex-1">
                            <div className={`font-semibold text-gray-900 dark:text-white ${inStoreMode ? 'text-lg' : 'text-sm'}`}>
                              {item.raw_text}
                            </div>
                            <div className="text-xs text-gray-500">
                              {item.quantity} {item.unit}
                            </div>
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                ))}

                {inStoreMode && checkedSavrItems.length > 0 && (
                  <div className="bg-gray-50 dark:bg-gray-800 border-t border-gray-200 dark:border-gray-700 p-3">
                    <button
                      type="button"
                      onClick={() => setShowCheckedCollapsed((v) => !v)}
                      className="text-xs font-bold text-gray-600 dark:text-gray-300 flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      Checked Items ({checkedSavrItems.length}) — {showCheckedCollapsed ? 'Hide' : 'Show'}
                    </button>
                    {showCheckedCollapsed && (
                      <div className="mt-2 space-y-1">
                        {checkedSavrItems.map((it) => (
                          <button
                            key={it.id}
                            type="button"
                            onClick={() => toggleSavrItemChecked(it)}
                            className="w-full text-left p-2 text-sm text-gray-500 line-through"
                          >
                            {it.raw_text}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {!inStoreMode && savrComparison && (
                <IngredientPriceComparison
                  savrComparison={savrComparison}
                  priceMode={priceMode}
                  onPriceModeChange={async (nextMode) => {
                    setPriceMode(nextMode);
                    const cmp = await shoppingListService.compareList(activeList.id, {
                      priceMode: nextMode,
                      storeIds: activeList.selected_store_ids || [],
                    });
                    setSavrComparison(cmp);
                  }}
                  onSwapSku={async (itemId, storeId, dealId) => {
                    await shoppingListService.updateItem(activeList.id, itemId, {
                      selected_sku_by_store: { [String(storeId)]: dealId },
                    });
                    await loadSavrListData(activeList.id);
                  }}
                  onCartMatch={async (sourceStoreId, listItemId, selectedDealId) => {
                    await shoppingListService.cartMatch(activeList.id, {
                      source_store_id: sourceStoreId,
                      list_item_id: listItemId,
                      selected_deal_id: selectedDealId,
                    });
                    toast.success(t('cart_matched_toast', 'Matched equivalent items across stores!'));
                    await loadSavrListData(activeList.id);
                  }}
                  onReportIssue={async (dealId, listItemId) => {
                    await shoppingListService.reportItemMatch({
                      deal_id: dealId,
                      list_item_id: listItemId,
                      issue_type: 'bad_match',
                      comment: 'Reported from shopping list',
                    });
                    toast.success('Issue reported!');
                  }}
                />
              )}
            </div>

            <div>
              {savrComparison && (
                <StoreComparison
                  stores={savrComparison.stores}
                  priceMode={priceMode}
                  onPriceModeChange={async (nextMode) => {
                    setPriceMode(nextMode);
                    const cmp = await shoppingListService.compareList(activeList.id, {
                      priceMode: nextMode,
                      storeIds: activeList.selected_store_ids || [],
                    });
                    setSavrComparison(cmp);
                  }}
                />
              )}
            </div>
          </div>
        )}

        <StoreSelectorModal
          isOpen={storeModalOpen}
          onClose={() => setStoreModalOpen(false)}
          stores={nearbyStores}
          selectedStoreIds={activeList?.selected_store_ids || []}
          onApply={async (ids) => {
            if (!activeList) return;
            await shoppingListService.updateList(activeList.id, { selected_store_ids: ids });
            await loadSavrListData(activeList.id);
          }}
        />

        <CheckoutHandoffModal
          isOpen={checkoutOpen}
          onClose={() => setCheckoutOpen(false)}
          listId={activeList?.id}
          selectedStoreId={savrComparison?.best_store_id}
        />

        <ShareListModal
          isOpen={shareOpen}
          onClose={() => setShareOpen(false)}
          listId={activeList?.id}
          isGuest={isGuest}
        />

        <AssistantDrawer
          isOpen={assistantOpen}
          onClose={() => setAssistantOpen(false)}
          activeListId={activeList?.id}
          initialLanguage={i18n?.language || 'en'}
          onListUpdated={(id) => loadSavrListData(id)}
        />
      </div>
    );
  }

  // Legacy Meal Plan Optimizer View (backwards-compatible with existing tests)
  if (!data || !data.recommended_stores) {
    return (
      <div className="p-8 text-center space-y-4">
        <p>No shopping list available. Generate a meal plan first!</p>
        <button
          type="button"
          onClick={() => setMode('savr')}
          className="px-5 py-2.5 rounded-xl bg-primary-600 text-white text-sm font-semibold"
        >
          Open Multi-Store List & Comparison
        </button>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
      <div className="lg:col-span-2">
        <div className="flex flex-col md:flex-row md:items-center justify-between mb-6 gap-4">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Shopping List</h1>
            <p className="text-sm text-gray-500 mt-1">
              Strategy:{' '}
              <span className="font-medium text-gray-700">
                {strategy === 'min_cost' ? 'Maximum Savings' : 'Convenience'}
              </span>
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-accent-500"
            >
              <option value="min_cost">Max Savings (Multi-Store)</option>
              <option value="convenience">Convenience (Fewer Stops)</option>
            </select>

            <button
              type="button"
              onClick={() => setInStoreMode((v) => !v)}
              className={`px-3 py-2 rounded-lg text-sm font-medium border ${
                inStoreMode ? 'bg-emerald-600 text-white border-emerald-600' : 'bg-white text-gray-700 border-gray-300'
              }`}
            >
              {t('in_store_mode', 'In-Store Mode')}
            </button>

            <button
              type="button"
              onClick={() => setMode('savr')}
              className="px-3 py-2 text-sm font-medium rounded-lg border border-primary-500 text-primary-600 bg-white"
            >
              Compare Lists
            </button>

            <button
              type="button"
              onClick={() => setShareOpen(true)}
              className="p-2 text-gray-600 hover:bg-gray-100 rounded-lg"
            >
              <Share2 className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={() => setShowDetailed(!showDetailed)}
              className="p-2 px-3 text-gray-600 hover:bg-gray-100 rounded-lg flex items-center gap-2 border border-gray-300 bg-white"
            >
              <ListCollapse className="w-5 h-5" />
              <span className="text-sm font-medium">
                {showDetailed ? 'Hide' : 'Show'} Details
              </span>
            </button>
          </div>
        </div>

        <div className="space-y-6">
          {data.recommended_stores.map((storeData, idx) => (
            <div key={idx} className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden relative">
              <div className="bg-gray-50 px-4 py-3 border-b border-gray-200 flex justify-between items-center">
                <div className="flex items-center gap-3">
                  <div className="bg-blue-100 text-blue-800 font-bold w-8 h-8 flex items-center justify-center rounded-full text-sm">
                    {idx + 1}
                  </div>
                  <div>
                    <h3 className="font-bold text-gray-900 text-lg">{storeData.store}</h3>
                    <span className="text-xs text-gray-500 flex items-center gap-1">
                      <MapPin className="w-3 h-3" /> Stop #{idx + 1}
                    </span>
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-bold text-gray-900">${storeData.subtotal.toFixed(2)}</div>
                  {storeData.savings > 0 && (
                    <div className="text-xs text-green-600 font-medium">
                      Save ${storeData.savings.toFixed(2)}
                    </div>
                  )}
                </div>
              </div>

              <div className="flex flex-col">
                {Object.entries(groupByCategory(storeData.items)).map(([category, items]) => (
                  <div key={category} className="border-b last:border-b-0 border-gray-100">
                    <div className="bg-gray-50/50 px-4 py-1.5 flex items-center justify-between border-b border-gray-100">
                      <h4 className="text-[10px] font-bold text-gray-400 uppercase tracking-widest">
                        {category}
                      </h4>
                      <span className="text-[10px] font-medium text-gray-400">
                        {items.length} {items.length === 1 ? 'item' : 'items'}
                      </span>
                    </div>
                    <div className="divide-y divide-gray-100">
                      {items.map((item, i) => {
                        const isChecked = !!checkedItems[`${storeData.store}-${item.name}`];
                        if (inStoreMode && isChecked && !showCheckedCollapsed) return null;
                        return (
                          <div
                            key={i}
                            className={`flex items-center hover:bg-gray-50 transition-colors ${
                              inStoreMode ? 'p-5 min-h-[60px]' : 'p-4'
                            } ${isChecked ? 'bg-gray-50/50 opacity-60' : ''}`}
                          >
                            <input
                              type="checkbox"
                              checked={isChecked}
                              onChange={() => toggleItem(storeData.store, item.name)}
                              className="w-5 h-5 text-accent-600 rounded border-gray-300 focus:ring-accent-500 mr-4 cursor-pointer"
                            />
                            <div className="flex-1">
                              <p className={`font-medium text-gray-900 ${isChecked ? 'line-through text-gray-500' : ''}`}>
                                {item.name}
                              </p>
                              <p className="text-xs text-gray-500">
                                {item.qty} {item.unit}
                              </p>
                            </div>
                            <div className="text-right">
                              <div className={`font-medium ${isChecked ? 'text-gray-400' : 'text-gray-900'}`}>
                                ${item.cost.toFixed(2)}
                              </div>
                              {item.discount_pct > 0 && !isChecked && (
                                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-red-100 text-red-800">
                                  -{item.discount_pct}%
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}

          {data.unmatched_items.length > 0 && (
            <div className="bg-gray-50 p-4 rounded-lg border border-gray-200">
              <h4 className="font-bold text-gray-700 mb-2">Items Not Found in Deal Database</h4>
              <ul className="list-disc list-inside text-sm text-gray-600">
                {data.unmatched_items.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {showDetailed && data.detailed_comparison && (
            <IngredientPriceComparison
              detailedComparison={data.detailed_comparison}
              allStores={data.all_stores}
              projectedSavings={data.total_savings}
            />
          )}
        </div>
      </div>

      <div>
        <div className="sticky top-24 space-y-6">
          <div className="bg-gradient-to-br from-green-50 to-emerald-50 p-6 rounded-2xl border border-green-100 text-center shadow-sm">
            <span className="inline-flex items-center justify-center p-3 bg-green-100 rounded-full mb-3 text-green-600">
              <DollarSign className="w-6 h-6" />
            </span>
            <span className="text-gray-600 font-medium block mb-1 uppercase text-xs tracking-wider">
              Total Savings
            </span>
            <span className="text-4xl font-extrabold text-green-600">
              ${data.total_savings.toFixed(2)}
            </span>
            <p className="text-sm text-green-700 mt-2 font-medium">
              {((data.total_savings / data.total_regular_cost) * 100).toFixed(0)}% off regular prices
            </p>
          </div>

          <div className="bg-gradient-to-br from-blue-50 to-indigo-50 p-6 rounded-2xl border border-blue-100 text-center shadow-sm">
            <span className="inline-flex items-center justify-center p-3 bg-blue-100 rounded-full mb-3 text-blue-600">
              <Zap className="w-6 h-6" />
            </span>
            <span className="text-gray-600 font-medium block mb-1 uppercase text-xs tracking-wider">
              Trip Efficiency
            </span>
            <span className="text-4xl font-extrabold text-blue-600">{data.trip_efficiency}%</span>
            <p className="text-sm text-blue-700 mt-2 font-medium">
              Coverage: {data.total_items_count - data.unmatched_items.length}/{data.total_items_count} items
            </p>
          </div>

          {data.single_store_comparison && data.single_store_comparison.length > 0 && (
            <StoreComparison
              stores={data.single_store_comparison}
              preferredStores={preferredStores}
              onTogglePreference={toggleStorePreference}
            />
          )}

          <div className="bg-white p-6 rounded-xl border border-gray-200 shadow-sm">
            <h3 className="font-bold text-gray-900 mb-4 flex items-center gap-2">
              <TrendingDown className="w-5 h-5 text-gray-500" />
              Cost Breakdown
            </h3>
            <div className="space-y-3">
              <div className="flex justify-between text-sm">
                <span className="text-gray-500">Regular Price</span>
                <span className="font-medium text-gray-900 line-through">
                  ${data.total_regular_cost.toFixed(2)}
                </span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-gray-500">Optimized Price</span>
                <span className="font-bold text-accent-600">${data.total_cost.toFixed(2)}</span>
              </div>
              <div className="h-px bg-gray-100 my-2"></div>
              <div className="flex justify-between text-sm font-bold">
                <span className="text-green-600">Your Savings</span>
                <span className="text-green-600">-${data.total_savings.toFixed(2)}</span>
              </div>
            </div>
          </div>

          <div className="bg-blue-50 p-4 rounded-xl border border-blue-100">
            <h4 className="font-bold text-blue-900 text-sm mb-2">Why these stores?</h4>
            <p className="text-xs text-blue-700 leading-relaxed">
              We found that splitting your trip between{' '}
              <strong>{data.recommended_stores.map((s) => s.store).join(' and ')}</strong> saves you
              the most money this week based on active flyers.
            </p>
          </div>
        </div>
      </div>

      <ShareListModal
        isOpen={shareOpen}
        onClose={() => setShareOpen(false)}
        listId={null}
        isGuest={isGuest}
      />
    </div>
  );
};

export default ShoppingListPage;
