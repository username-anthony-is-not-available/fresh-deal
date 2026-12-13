import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import {
  ChefHat,
  ShoppingBag,
  DollarSign,
  RefreshCw,
  Clock,
  Sparkles,
  Store,
  Mic,
  MicOff,
  Camera,
  ArrowRight,
  MessageSquarePlus,
} from "lucide-react";
import api from "../services/api";
import shoppingListService from "../services/shoppingListService";
import { useAuth } from "../context/AuthContext";
import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";
import StoreSelectorModal from "../components/StoreSelectorModal";
import IngredientPriceComparison from "../components/IngredientPriceComparison";
import StoreComparison from "../components/StoreComparison";
import CheckoutHandoffModal from "../components/CheckoutHandoffModal";
import ShareListModal from "../components/ShareListModal";
import AssistantDrawer from "../components/AssistantDrawer";
import { useSpeechToText } from "../hooks/useSpeechToText";

const HomePage = () => {
  const { t, i18n } = useTranslation();
  const auth = useAuth() || {};
  const isGuest = auth.isGuest ?? !auth.user;

  const [isScraping, setIsScraping] = useState(false);
  const [lastScraped, setLastScraped] = useState(null);
  const [activeDealsCount, setActiveDealsCount] = useState(null);

  // Zero-friction guest & quick list comparison state
  const [rawListText, setRawListText] = useState("");
  const [postalCode, setPostalCode] = useState("H4T1V6");
  const [nearbyStores, setNearbyStores] = useState([]);
  const [selectedStoreIds, setSelectedStoreIds] = useState([]);
  const [storeModalOpen, setStoreModalOpen] = useState(false);
  const [activeListId, setActiveListId] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [priceMode, setPriceMode] = useState("shelf");
  const [comparing, setComparing] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const photoInputRef = useRef(null);

  const { isSupported: speechSupported, isListening, startListening, stopListening } =
    useSpeechToText({
      language: i18n?.language || "en",
      onResult: (text) => {
        setRawListText((prev) => (prev ? `${prev}\n${text}` : text));
      },
    });

  useEffect(() => {
    fetchLastScrapedInfo();
  }, []);

  const fetchLastScrapedInfo = async () => {
    try {
      const data = await api.get("/scrape/last-scraped");
      if (data) {
        setLastScraped(data.last_scraped_at);
        setActiveDealsCount(data.total_active_deals);
      }
    } catch (e) {
      console.warn("Could not fetch last scraped timestamp", e);
    }
  };

  const handleScrapeLocalFlyers = async () => {
    setIsScraping(true);
    const toastId = toast.loading("Scraping Quebec flyers (Metro, Maxi, Super C, IGA, Walmart)...");
    try {
      const res = await api.post("/scrape/trigger");
      toast.success("Quebec weekly flyers scraped & updated successfully!", { id: toastId });
      if (res && res.timestamp) {
        setLastScraped(res.timestamp);
      }
      fetchLastScrapedInfo();
    } catch (err) {
      console.error("Flyer scrape failed", err);
      toast.error("Failed to scrape flyers. Please try again or check logs.", { id: toastId });
    } finally {
      setIsScraping(false);
    }
  };

  const loadStores = async () => {
    try {
      const stores = await shoppingListService.getNearbyStores({ postal_code: postalCode });
      if (Array.isArray(stores)) {
        setNearbyStores(stores);
        if (selectedStoreIds.length === 0 && stores.length > 0) {
          setSelectedStoreIds(stores.slice(0, 5).map((s) => s.id));
        }
        return stores;
      }
    } catch {
      toast.error("Could not load nearby stores.");
    }
    return [];
  };

  const handleOpenStoreSelector = async () => {
    if (nearbyStores.length === 0) {
      await loadStores();
    }
    setStoreModalOpen(true);
  };

  const runCompare = async (overrideMode = priceMode, overrideStoreIds = selectedStoreIds) => {
    if (!rawListText.trim() && !activeListId) {
      toast.error("Enter or paste at least one grocery item.");
      return;
    }
    setComparing(true);
    try {
      let storeIds = overrideStoreIds;
      if (!storeIds.length) {
        const stores = await loadStores();
        storeIds = stores.slice(0, 5).map((s) => s.id);
      }
      let listId = activeListId;
      if (!listId) {
        try {
          const created = await shoppingListService.createList({
            name: "Quick Compare Basket",
            selected_store_ids: storeIds,
            raw_text: rawListText,
          });
          listId = created.id;
          setActiveListId(listId);
        } catch (err) {
          if (err?.response?.status === 403) {
            const lists = await shoppingListService.getLists();
            if (Array.isArray(lists) && lists.length > 0) {
              listId = lists[0].id;
              setActiveListId(listId);
              await shoppingListService.addItems(listId, { raw_text: rawListText });
            } else {
              throw err;
            }
          } else {
            throw err;
          }
        }
      } else {
        await shoppingListService.updateList(listId, { selected_store_ids: storeIds });
      }

      const cmp = await shoppingListService.compareList(listId, {
        priceMode: overrideMode,
        storeIds,
      });
      setComparison(cmp);
    } catch (err) {
      if (err?.response?.data?.detail?.code === "ACCOUNT_REQUIRED") {
        setShareOpen(true);
      } else {
        toast.error("Could not compare basket prices.");
      }
    } finally {
      setComparing(false);
    }
  };

  const handleSwapSku = async (itemId, storeId, dealId) => {
    if (!activeListId) return;
    await shoppingListService.updateItem(activeListId, itemId, {
      selected_sku_by_store: { [String(storeId)]: dealId },
    });
    const cmp = await shoppingListService.compareList(activeListId, {
      priceMode,
      storeIds: selectedStoreIds,
    });
    setComparison(cmp);
  };

  const handleCartMatch = async (sourceStoreId, listItemId, selectedDealId) => {
    if (!activeListId) return;
    await shoppingListService.cartMatch(activeListId, {
      source_store_id: sourceStoreId,
      list_item_id: listItemId,
      selected_deal_id: selectedDealId,
    });
    toast.success(t("cart_matched_toast", "Matched equivalent items across stores!"));
    const cmp = await shoppingListService.compareList(activeListId, {
      priceMode,
      storeIds: selectedStoreIds,
    });
    setComparison(cmp);
  };

  const handleReportIssue = async (dealId, listItemId) => {
    try {
      await shoppingListService.reportItemMatch({
        deal_id: dealId,
        list_item_id: listItemId,
        issue_type: "bad_match",
        comment: "Flagged from comparison table",
      });
      toast.success("Issue reported. Thank you!");
    } catch {
      toast.error("Failed to report issue.");
    }
  };

  const handlePhotoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setComparing(true);
    try {
      let listId = activeListId;
      if (!listId) {
        const stores = nearbyStores.length ? nearbyStores : await loadStores();
        const storeIds = selectedStoreIds.length ? selectedStoreIds : stores.slice(0, 5).map((s) => s.id);
        setSelectedStoreIds(storeIds);
        const created = await shoppingListService.createList({
          name: "Photo List",
          selected_store_ids: storeIds,
        });
        listId = created.id;
        setActiveListId(listId);
      }
      const res = await shoppingListService.importPhoto(listId, file, i18n?.language || "en");
      if (res?.comparison) setComparison(res.comparison);
      toast.success(`Imported ${res?.items_added?.length || 0} items from photo!`);
    } catch {
      toast.error("Could not import photo list.");
    } finally {
      setComparing(false);
      e.target.value = "";
    }
  };

  const formattedDate = lastScraped
    ? new Date(lastScraped).toLocaleDateString("en-CA", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

  return (
    <div className="max-w-5xl mx-auto">
      <div className="text-center mb-8">
        <h1 className="text-4xl md:text-5xl font-bold text-gray-900 dark:text-white mb-6 transition-colors">
          Eat Healthy. <span className="text-primary-600">Save Money.</span>
          <br />
          Shop Smarter.
        </h1>
        <p className="text-xl text-gray-600 dark:text-gray-400 mb-8 max-w-2xl mx-auto transition-colors">
          Automatically discover grocery deals in Quebec, generate personalized
          meal plans, and save $30–$50 on your weekly shopping bill.
        </p>

        {/* Zero-Friction Guest Instant Basket Compare Card */}
        <div className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-2xl p-6 mb-8 shadow-sm text-left">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <div>
              <h2 className="text-lg font-bold text-gray-900 dark:text-white">
                {t("guest_compare_cta", "Compare Your Grocery Basket Instantly")}
              </h2>
              <p className="text-xs text-gray-500">
                No sign-up required — paste a list, pick up to 5 stores, and compare shelf vs unit prices.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={postalCode}
                onChange={(e) => setPostalCode(e.target.value.toUpperCase())}
                aria-label="Postal code"
                className="w-24 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
              />
              <button
                type="button"
                onClick={handleOpenStoreSelector}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800"
              >
                <Store className="w-4 h-4 text-primary-600" />
                {t("select_stores", "Select Stores")} ({selectedStoreIds.length}/5)
              </button>
            </div>
          </div>

          <textarea
            rows={3}
            value={rawListText}
            onChange={(e) => setRawListText(e.target.value)}
            placeholder={t(
              "guest_list_placeholder",
              "Paste or type items (e.g. 2 L milk, 1 dozen eggs, 500 g chicken breast)"
            )}
            className="w-full p-3 rounded-xl border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white text-sm mb-3"
          />

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <input
                ref={photoInputRef}
                type="file"
                accept="image/*,.pdf"
                className="hidden"
                onChange={handlePhotoUpload}
              />
              <button
                type="button"
                onClick={() => photoInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-50"
              >
                <Camera className="w-4 h-4" />
                {t("snap_list_photo", "Photo-to-List")}
              </button>
              <button
                type="button"
                onClick={() => (isListening ? stopListening() : startListening())}
                disabled={!speechSupported}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-50 disabled:opacity-50"
              >
                {isListening ? <MicOff className="w-4 h-4 text-red-500" /> : <Mic className="w-4 h-4" />}
                {t("voice_input", "Voice Input")}
              </button>
              <button
                type="button"
                onClick={() => setAssistantOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-50"
              >
                <MessageSquarePlus className="w-4 h-4 text-primary-600" />
                {t("ai_assistant", "AI List Assistant")}
              </button>
            </div>

            <button
              type="button"
              disabled={comparing}
              onClick={() => runCompare(priceMode, selectedStoreIds)}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary-600 hover:bg-primary-700 text-white text-sm font-bold shadow-sm disabled:opacity-50"
            >
              <span>{comparing ? "Comparing..." : t("compare_prices_now", "Compare Prices")}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {comparison && (
            <div className="mt-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setCheckoutOpen(true)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                  >
                    {t("checkout_handoff", "Checkout Handoff")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShareOpen(true)}
                    className="px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-semibold text-gray-700 dark:text-gray-200"
                  >
                    {t("share_list", "Share List")}
                  </button>
                  <Link
                    to={`/list?listId=${activeListId}`}
                    className="px-3 py-1.5 rounded-lg border border-primary-500 text-primary-600 text-xs font-semibold"
                  >
                    Open In-Store Mode
                  </Link>
                </div>
              </div>

              <StoreComparison
                stores={comparison.stores}
                priceMode={priceMode}
                onPriceModeChange={(mode) => {
                  setPriceMode(mode);
                  runCompare(mode, selectedStoreIds);
                }}
              />

              <IngredientPriceComparison
                savrComparison={comparison}
                priceMode={priceMode}
                onPriceModeChange={(mode) => {
                  setPriceMode(mode);
                  runCompare(mode, selectedStoreIds);
                }}
                onSwapSku={handleSwapSku}
                onCartMatch={handleCartMatch}
                onReportIssue={handleReportIssue}
              />
            </div>
          )}
        </div>

        {/* One-Click Scrape Local Flyers Action Card */}
        <div className="bg-gradient-to-r from-emerald-500/10 via-primary-500/10 to-teal-500/10 border border-emerald-500/30 dark:border-emerald-500/20 rounded-2xl p-6 mb-10 shadow-sm max-w-2xl mx-auto backdrop-blur-sm">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="text-left">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                <h3 className="text-lg font-bold text-gray-900 dark:text-white">
                  Local Quebec Flyers
                </h3>
              </div>
              <p className="text-sm text-gray-600 dark:text-gray-400 mt-1 flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-gray-400" />
                {formattedDate ? (
                  <span>
                    Last updated: <strong className="text-gray-800 dark:text-gray-200">{formattedDate}</strong>
                    {activeDealsCount !== null && ` (${activeDealsCount} active deals)`}
                  </span>
                ) : (
                  <span>Flyers ready for weekly sync</span>
                )}
              </p>
            </div>

            <button
              id="scrape-flyers-now-btn"
              onClick={handleScrapeLocalFlyers}
              disabled={isScraping}
              className={`flex items-center gap-2 px-5 py-2.5 rounded-xl font-semibold text-sm text-white shadow transition-all ${
                isScraping
                  ? "bg-gray-400 cursor-not-allowed"
                  : "bg-emerald-600 hover:bg-emerald-700 active:scale-95 shadow-emerald-600/20"
              }`}
            >
              <RefreshCw className={`w-4 h-4 ${isScraping ? "animate-spin" : ""}`} />
              {isScraping ? "Scraping Circulars..." : "Scrape Local Flyers Now"}
            </button>
          </div>
        </div>

        <div className="flex justify-center gap-8 mb-12">
          <div className="flex flex-col items-center">
            <div className="bg-primary-100 dark:bg-primary-900/20 p-3 rounded-full mb-2 transition-colors">
              <DollarSign className="w-6 h-6 text-primary-600" />
            </div>
            <span className="font-medium dark:text-gray-300">Find Best Deals</span>
          </div>
          <div className="flex flex-col items-center">
            <div className="bg-accent-100 dark:bg-accent-900/20 p-3 rounded-full mb-2 transition-colors">
              <ChefHat className="w-6 h-6 text-accent-600" />
            </div>
            <span className="font-medium dark:text-gray-300">AI Meal Planning</span>
          </div>
          <div className="flex flex-col items-center">
            <div className="bg-blue-100 dark:bg-blue-900/20 p-3 rounded-full mb-2 transition-colors">
              <ShoppingBag className="w-6 h-6 text-blue-600" />
            </div>
            <span className="font-medium dark:text-gray-300">Smart Lists</span>
          </div>
        </div>
      </div>

      <div className="text-center">
        <Link
          to="/register"
          className="bg-primary-600 text-white py-3 px-8 rounded-lg hover:bg-primary-700 font-bold text-lg shadow-md transition-transform transform hover:-translate-y-0.5"
        >
          Get Started
        </Link>
        <p className="mt-4 text-gray-600 dark:text-gray-400">
          Already have an account?{" "}
          <Link to="/login" className="text-primary-600 hover:underline">
            Login
          </Link>
        </p>
      </div>

      <StoreSelectorModal
        isOpen={storeModalOpen}
        onClose={() => setStoreModalOpen(false)}
        stores={nearbyStores}
        selectedStoreIds={selectedStoreIds}
        onApply={(ids) => {
          setSelectedStoreIds(ids);
          if (activeListId) {
            runCompare(priceMode, ids);
          }
        }}
      />

      <CheckoutHandoffModal
        isOpen={checkoutOpen}
        onClose={() => setCheckoutOpen(false)}
        listId={activeListId}
        selectedStoreId={comparison?.best_store_id || selectedStoreIds[0]}
      />

      <ShareListModal
        isOpen={shareOpen}
        onClose={() => setShareOpen(false)}
        listId={activeListId}
        isGuest={isGuest}
      />

      <AssistantDrawer
        isOpen={assistantOpen}
        onClose={() => setAssistantOpen(false)}
        activeListId={activeListId}
        initialLanguage={i18n?.language || "en"}
        onListUpdated={(id) => {
          if (id) {
            setActiveListId(id);
            shoppingListService
              .compareList(id, { priceMode, storeIds: selectedStoreIds })
              .then(setComparison)
              .catch(() => {});
          }
        }}
      />
    </div>
  );
};

export default HomePage;
