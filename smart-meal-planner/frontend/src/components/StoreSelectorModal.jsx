import React, { useState, useMemo } from 'react';
import { MapPin, List, Map as MapIcon, Check, X, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';

const StoreSelectorModal = ({
  isOpen,
  onClose,
  stores = [],
  selectedStoreIds = [],
  onApply,
  maxStores = 5,
}) => {
  const { t } = useTranslation();
  const [viewMode, setViewMode] = useState('list');
  const [search, setSearch] = useState('');
  const [localSelected, setLocalSelected] = useState(selectedStoreIds);

  React.useEffect(() => {
    setLocalSelected(selectedStoreIds);
  }, [selectedStoreIds, isOpen]);

  const filteredStores = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return stores;
    return stores.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.chain.toLowerCase().includes(q) ||
        (s.postal_code || '').toLowerCase().includes(q)
    );
  }, [stores, search]);

  const mapPins = useMemo(() => {
    const withCoords = filteredStores.filter(
      (s) => typeof s.latitude === 'number' && typeof s.longitude === 'number'
    );
    if (withCoords.length === 0) return [];
    const lats = withCoords.map((s) => s.latitude);
    const lons = withCoords.map((s) => s.longitude);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const latSpan = Math.max(0.02, maxLat - minLat);
    const lonSpan = Math.max(0.02, maxLon - minLon);

    return withCoords.map((s, idx) => {
      const x =
        maxLon === minLon
          ? 20 + ((idx * 17) % 60)
          : 15 + ((s.longitude - minLon) / lonSpan) * 70;
      const y =
        maxLat === minLat
          ? 25 + ((idx * 19) % 50)
          : 85 - ((s.latitude - minLat) / latSpan) * 70;
      return { ...s, x, y };
    });
  }, [filteredStores]);

  if (!isOpen) return null;

  const toggleStore = (storeId) => {
    setLocalSelected((prev) => {
      if (prev.includes(storeId)) {
        return prev.filter((id) => id !== storeId);
      }
      if (prev.length >= maxStores) {
        return prev;
      }
      return [...prev, storeId];
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={t('store_selector_title', 'Select Up to 5 Nearby Stores')}
    >
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-2xl w-full overflow-hidden border border-gray-200 dark:border-gray-700">
        <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-gray-900 dark:text-white">
              {t('store_selector_title', 'Select Up to 5 Nearby Stores')}
            </h2>
            <p className="text-xs text-gray-500">
              {localSelected.length}/{maxStores} selected
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close store selector"
            className="p-1.5 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4 border-b border-gray-100 dark:border-gray-800 flex flex-wrap gap-3 items-center justify-between">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search store, chain, or postal code..."
              className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
            />
          </div>
          <div className="inline-flex rounded-lg border border-gray-200 dark:border-gray-700 p-0.5 bg-gray-100 dark:bg-gray-800">
            <button
              type="button"
              onClick={() => setViewMode('list')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold ${
                viewMode === 'list'
                  ? 'bg-white dark:bg-gray-900 text-primary-600 shadow-sm'
                  : 'text-gray-600 dark:text-gray-300'
              }`}
            >
              <List className="w-3.5 h-3.5" />
              {t('list_view', 'List View')}
            </button>
            <button
              type="button"
              onClick={() => setViewMode('map')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold ${
                viewMode === 'map'
                  ? 'bg-white dark:bg-gray-900 text-primary-600 shadow-sm'
                  : 'text-gray-600 dark:text-gray-300'
              }`}
            >
              <MapIcon className="w-3.5 h-3.5" />
              {t('map_view', 'Map View')}
            </button>
          </div>
        </div>

        <div className="p-4 max-h-80 overflow-y-auto">
          {viewMode === 'map' ? (
            <div data-testid="store-map-view" className="space-y-3">
              <div className="relative w-full h-60 rounded-xl bg-gradient-to-br from-emerald-50 to-sky-50 dark:from-gray-800 dark:to-gray-900 border border-gray-200 dark:border-gray-700 overflow-hidden">
                <svg viewBox="0 0 100 100" className="w-full h-full">
                  <path d="M0 25 H100 M0 50 H100 M0 75 H100 M25 0 V100 M50 0 V100 M75 0 V100" stroke="currentColor" strokeOpacity="0.08" strokeWidth="0.4" />
                </svg>
                {mapPins.map((pin) => {
                  const selected = localSelected.includes(pin.id);
                  return (
                    <button
                      key={pin.id}
                      type="button"
                      onClick={() => toggleStore(pin.id)}
                      style={{ left: `${pin.x}%`, top: `${pin.y}%` }}
                      className={`-translate-x-1/2 -translate-y-1/2 absolute px-2 py-1 rounded-full text-xs font-bold shadow flex items-center gap-1 transition-transform ${
                        selected
                          ? 'bg-primary-600 text-white scale-110 ring-2 ring-primary-200'
                          : 'bg-white dark:bg-gray-800 text-gray-800 dark:text-gray-200 border border-gray-300'
                      }`}
                    >
                      <MapPin className="w-3 h-3" />
                      <span>{pin.chain}</span>
                    </button>
                  );
                })}
                {mapPins.length === 0 && (
                  <div className="absolute inset-0 flex items-center justify-center text-sm text-gray-500">
                    No geocoded stores match your search.
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              {filteredStores.map((store) => {
                const selected = localSelected.includes(store.id);
                const disabled = !selected && localSelected.length >= maxStores;
                return (
                  <button
                    key={store.id}
                    type="button"
                    disabled={disabled}
                    onClick={() => toggleStore(store.id)}
                    className={`w-full text-left p-3 rounded-xl border flex items-center justify-between transition-colors ${
                      selected
                        ? 'border-primary-500 bg-primary-50/70 dark:bg-primary-900/20'
                        : 'border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-800'
                    } ${disabled ? 'opacity-50 cursor-not-allowed' : ''}`}
                  >
                    <div>
                      <div className="font-semibold text-sm text-gray-900 dark:text-white">
                        {store.name}
                      </div>
                      <div className="text-xs text-gray-500">
                        {store.chain} • {store.postal_code}
                        {typeof store.distance_km === 'number' && ` • ${store.distance_km} km`}
                      </div>
                    </div>
                    <div
                      className={`w-6 h-6 rounded-full flex items-center justify-center border ${
                        selected
                          ? 'bg-primary-600 border-primary-600 text-white'
                          : 'border-gray-300 dark:border-gray-600'
                      }`}
                    >
                      {selected && <Check className="w-4 h-4" />}
                    </div>
                  </button>
                );
              })}
              {filteredStores.length === 0 && (
                <p className="text-center text-sm text-gray-500 py-6">No stores found.</p>
              )}
            </div>
          )}
        </div>

        <div className="p-4 border-t border-gray-200 dark:border-gray-700 flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => {
              onApply(localSelected);
              onClose();
            }}
            className="px-5 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 rounded-lg shadow-sm"
          >
            Apply ({localSelected.length})
          </button>
        </div>
      </div>
    </div>
  );
};

export default StoreSelectorModal;
