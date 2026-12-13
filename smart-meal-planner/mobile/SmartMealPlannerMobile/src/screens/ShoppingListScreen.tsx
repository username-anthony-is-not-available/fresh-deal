// src/screens/ShoppingListScreen.tsx
import React, {useEffect, useState, useCallback} from 'react';
import {
  View,
  Text,
  ScrollView,
  ActivityIndicator,
  StyleSheet,
  SafeAreaView,
  RefreshControl,
  TouchableOpacity,
  TextInput,
  Linking,
  Share,
} from 'react-native';
import {
  getShoppingList,
  getOfflineCheckedItems,
  toggleOfflineItemChecked,
  getNamedLists,
  compareNamedList,
  updateNamedListItem,
  cartMatchItem,
  generateCheckoutLink,
  sendAssistantVoiceText,
} from '../services/api';
import StoreCard from '../components/StoreCard';
import IngredientItem from '../components/IngredientItem';
import {useAuth} from '../context/AuthContext';
import {useTheme} from '../context/ThemeContext';

interface ShoppingItem {
  product_name: string;
  quantity: number;
  unit: string;
  price: number;
  category?: string;
}

interface StoreData {
  items: ShoppingItem[];
  total_cost: number;
}

interface ShoppingListData {
  [storeName: string]: StoreData;
}

export interface SpeechInputAdapter {
  startListening: (onResult: (transcript: string) => void) => void;
}

interface ShoppingListScreenProps {
  speechAdapter?: SpeechInputAdapter;
}

const ShoppingListScreen: React.FC<ShoppingListScreenProps> = ({speechAdapter}) => {
  const [shoppingList, setShoppingList] = useState<ShoppingListData | null>(null);
  const [namedList, setNamedList] = useState<any>(null);
  const [comparison, setComparison] = useState<any>(null);
  const [priceMode, setPriceMode] = useState<'shelf' | 'unit'>('shelf');
  const [inStoreMode, setInStoreMode] = useState(false);
  const [showCheckedCollapsed, setShowCheckedCollapsed] = useState(false);
  const [voiceDraft, setVoiceDraft] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<number | null>(null);
  const [isOffline, setIsOffline] = useState(false);
  const {user} = useAuth();
  const {colors} = useTheme();

  const fetchShoppingList = useCallback(async () => {
    if (!user) {
      setError('You must be logged in to see your shopping list.');
      setLoading(false);
      return;
    }
    try {
      setError(null);
      const [result, offlineChecked] = await Promise.all([
        getShoppingList(user.id),
        getOfflineCheckedItems(user.id),
      ]);
      setShoppingList(result.data?.min_cost_stores || null);
      setCheckedItems(offlineChecked);
      setLastUpdated(result.timestamp);
      setIsOffline(result.isOffline);

      try {
        const lists = await getNamedLists();
        if (Array.isArray(lists) && lists.length > 0) {
          setNamedList(lists[0]);
          const cmp = await compareNamedList(lists[0].id, priceMode);
          setComparison(cmp);
        }
      } catch {
        // Optional SAVR comparison fallback when backend lacks named lists
      }
    } catch (e) {
      setError('Failed to load shopping list. Please try again later.');
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [user?.id, priceMode]);

  useEffect(() => {
    setLoading(true);
    fetchShoppingList();
  }, [fetchShoppingList]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await fetchShoppingList();
    setRefreshing(false);
  }, [fetchShoppingList]);

  const handleToggleItem = async (productName: string) => {
    if (!user) return;
    const updated = await toggleOfflineItemChecked(user.id, productName);
    setCheckedItems(updated);
  };

  const handleToggleNamedItem = async (item: any) => {
    if (!namedList) return;
    const next = !item.is_checked;
    setNamedList((prev: any) => ({
      ...prev,
      items: prev.items.map((i: any) =>
        i.id === item.id ? {...i, is_checked: next} : i,
      ),
    }));
    await handleToggleItem(item.raw_text);
    try {
      await updateNamedListItem(namedList.id, item.id, {is_checked: next});
    } catch {
      // Offline persistence handled via toggleOfflineItemChecked
    }
  };

  const handleVoiceSubmit = async (textOverride?: string) => {
    const text = (textOverride ?? voiceDraft).trim();
    if (!text) return;
    setVoiceDraft('');
    try {
      await sendAssistantVoiceText(text, namedList?.id);
      await fetchShoppingList();
    } catch (err) {
      console.error('Voice assistant failed:', err);
    }
  };

  const handleVoicePress = () => {
    if (speechAdapter) {
      setIsListening(true);
      speechAdapter.startListening((transcript: string) => {
        setIsListening(false);
        setVoiceDraft(transcript);
        handleVoiceSubmit(transcript);
      });
    } else if (voiceDraft.trim()) {
      handleVoiceSubmit();
    }
  };

  const handleCartMatch = async (
    sourceStoreId: number,
    listItemId: number,
    selectedDealId: number,
  ) => {
    if (!namedList) return;
    await cartMatchItem(namedList.id, {
      source_store_id: sourceStoreId,
      list_item_id: listItemId,
      selected_deal_id: selectedDealId,
    });
    const cmp = await compareNamedList(namedList.id, priceMode);
    setComparison(cmp);
  };

  const handleCheckout = async (provider: 'instacart' | 'pc_express' | 'voila') => {
    if (!namedList) return;
    const res = await generateCheckoutLink(
      namedList.id,
      provider,
      comparison?.best_store_id,
    );
    if (res?.url) {
      Linking.openURL(res.url).catch(() => {});
    } else if (res?.fallback_text) {
      Share.share({message: res.fallback_text}).catch(() => {});
    }
  };

  if (loading) {
    return (
      <View style={[styles.centered, {backgroundColor: colors.background}]}>
        <ActivityIndicator size="large" color={colors.primary} />
      </View>
    );
  }

  if (error && !shoppingList && !namedList) {
    return (
      <View style={[styles.centered, {backgroundColor: colors.background}]}>
        <Text style={[styles.errorText, {color: colors.error}]}>{error}</Text>
      </View>
    );
  }

  if (!shoppingList && !namedList) {
    return (
      <View style={[styles.centered, {backgroundColor: colors.background}]}>
        <Text style={{color: colors.text}}>
          No shopping list found. Generate a meal plan first!
        </Text>
      </View>
    );
  }

  // Group named list items by aisle_category for In-Store Mode
  const namedItems: any[] = namedList?.items || [];
  const activeNamedItems = inStoreMode
    ? namedItems.filter(i => !i.is_checked)
    : namedItems;
  const checkedNamedItems = namedItems.filter(i => i.is_checked);
  const aisleGroups = activeNamedItems.reduce((acc: Record<string, any[]>, it) => {
    const aisle = it.aisle_category || 'Grocery';
    if (!acc[aisle]) acc[aisle] = [];
    acc[aisle].push(it);
    return acc;
  }, {});

  return (
    <SafeAreaView style={[styles.container, {backgroundColor: colors.background}]}>
      {isOffline && (
        <View style={[styles.offlineBanner, {backgroundColor: colors.accent}]}>
          <Text style={styles.offlineText}>
            Offline Mode: Stored locally for in-store checkoffs
          </Text>
        </View>
      )}
      <ScrollView
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={colors.primary}
          />
        }>
        <View style={[styles.headerContainer, {backgroundColor: colors.surface}]}>
          <Text style={[styles.header, {color: colors.text}]}>
            {namedList?.name || 'Your Shopping List'}
          </Text>
          {lastUpdated && (
            <Text style={[styles.lastUpdatedText, {color: colors.textSecondary}]}>
              Last updated: {new Date(lastUpdated).toLocaleString()}
            </Text>
          )}

          {/* In-Store Mode & Shelf/Unit Toggle Bar */}
          <View style={styles.controlsRow}>
            <TouchableOpacity
              testID="in-store-mode-toggle"
              onPress={() => setInStoreMode(v => !v)}
              style={[
                styles.pillBtn,
                {backgroundColor: inStoreMode ? colors.primary : colors.background},
              ]}>
              <Text style={{color: inStoreMode ? '#fff' : colors.text, fontWeight: '600'}}>
                {inStoreMode ? 'In-Store Mode: ON' : 'In-Store Mode'}
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              testID="price-mode-toggle"
              onPress={() =>
                setPriceMode(m => (m === 'shelf' ? 'unit' : 'shelf'))
              }
              style={[styles.pillBtn, {backgroundColor: colors.background}]}>
              <Text style={{color: colors.text, fontWeight: '600'}}>
                {priceMode === 'unit' ? 'Unit Price' : 'Shelf Price'}
              </Text>
            </TouchableOpacity>
          </View>

          {/* Voice / Quick-Add Bar */}
          <View style={styles.voiceRow}>
            <TextInput
              testID="voice-assistant-input"
              value={voiceDraft}
              onChangeText={setVoiceDraft}
              placeholder="Speak or type items (e.g. 2 L milk)..."
              placeholderTextColor={colors.textSecondary}
              style={[
                styles.voiceInput,
                {color: colors.text, borderColor: colors.textSecondary},
              ]}
            />
            <TouchableOpacity
              testID="voice-mic-button"
              onPress={handleVoicePress}
              style={[styles.micBtn, {backgroundColor: colors.primary}]}>
              <Text style={{color: '#fff', fontWeight: 'bold'}}>
                {isListening ? 'Listening...' : 'Mic'}
              </Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* SAVR Named List & Multi-Store Comparison */}
        {namedList && (
          <View style={{padding: 12}}>
            {comparison?.stores?.length > 0 && (
              <View style={styles.storeRow}>
                {comparison.stores.map((st: any) => (
                  <View key={st.store_id} style={[styles.storeChip, {backgroundColor: colors.surface}]}>
                    <Text style={{color: colors.text, fontWeight: 'bold'}}>
                      {st.store_name} {st.is_best ? '(Best)' : ''}
                    </Text>
                    <Text style={{color: colors.primary, fontWeight: 'bold'}}>
                      ${Number(priceMode === 'unit' ? st.unit_price_total : st.shelf_total).toFixed(2)}
                    </Text>
                  </View>
                ))}
              </View>
            )}

            {Object.entries(aisleGroups).map(([aisle, aisleItems]) => (
              <View key={aisle} style={styles.aisleSection}>
                <Text style={[styles.aisleHeader, {color: colors.textSecondary}]}>
                  {aisle.toUpperCase()}
                </Text>
                {aisleItems.map((it: any) => {
                  const cmpItem = comparison?.items?.find(
                    (c: any) => c.list_item_id === it.id,
                  );
                  const bestSid = comparison?.best_store_id || comparison?.stores?.[0]?.store_id;
                  const matchObj =
                    cmpItem?.matches_by_store?.[String(bestSid)] ||
                    cmpItem?.matches_by_store?.[bestSid];
                  const rec = matchObj?.recommended;
                  return (
                    <View key={it.id} style={[inStoreMode ? styles.largeRow : styles.stdRow, {backgroundColor: colors.surface}]}>
                      <TouchableOpacity
                        testID={`aisle-item-${it.id}`}
                        onPress={() => handleToggleNamedItem(it)}
                        style={{flex: 1}}>
                        <Text
                          style={{
                            color: colors.text,
                            fontSize: inStoreMode ? 18 : 15,
                            fontWeight: '600',
                            textDecorationLine: it.is_checked ? 'line-through' : 'none',
                          }}>
                          {it.raw_text}
                        </Text>
                        <Text style={{color: colors.textSecondary, fontSize: 12}}>
                          {it.quantity} {it.unit}
                          {rec ? ` • $${Number(rec.price).toFixed(2)}` : ''}
                        </Text>
                      </TouchableOpacity>
                      {rec && bestSid && (
                        <TouchableOpacity
                          testID={`cart-match-${it.id}`}
                          onPress={() => handleCartMatch(bestSid, it.id, rec.deal_id)}
                          style={[styles.cartMatchBtn, {borderColor: colors.primary}]}>
                          <Text style={{color: colors.primary, fontSize: 12, fontWeight: '600'}}>
                            Cart Match
                          </Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  );
                })}
              </View>
            ))}

            {inStoreMode && checkedNamedItems.length > 0 && (
              <TouchableOpacity
                onPress={() => setShowCheckedCollapsed(v => !v)}
                style={{padding: 12}}>
                <Text style={{color: colors.textSecondary, fontWeight: '600'}}>
                  Checked ({checkedNamedItems.length}) — {showCheckedCollapsed ? 'Hide' : 'Show'}
                </Text>
              </TouchableOpacity>
            )}

            <View style={styles.checkoutRow}>
              <TouchableOpacity
                testID="checkout-instacart-btn"
                onPress={() => handleCheckout('instacart')}
                style={[styles.checkoutBtn, {backgroundColor: colors.primary}]}>
                <Text style={{color: '#fff', fontWeight: 'bold'}}>Instacart Checkout</Text>
              </TouchableOpacity>
              <TouchableOpacity
                testID="checkout-pcexpress-btn"
                onPress={() => handleCheckout('pc_express')}
                style={[styles.checkoutBtn, {backgroundColor: colors.accent}]}>
                <Text style={{color: '#000', fontWeight: 'bold'}}>PC Express</Text>
              </TouchableOpacity>
            </View>
          </View>
        )}

        {/* Legacy Meal-Plan Store Cards */}
        {shoppingList &&
          Object.entries(shoppingList).map(([storeName, storeData]) => (
            <StoreCard
              key={storeName}
              storeName={storeName}
              totalCost={storeData.total_cost}>
              {storeData.items.map(item => (
                <IngredientItem
                  key={item.product_name}
                  name={item.product_name}
                  quantity={item.quantity}
                  unit={item.unit}
                  price={item.price}
                  checked={!!checkedItems[item.product_name]}
                  onToggle={() => handleToggleItem(item.product_name)}
                />
              ))}
            </StoreCard>
          ))}
      </ScrollView>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  container: {flex: 1},
  centered: {flex: 1, justifyContent: 'center', alignItems: 'center', padding: 20},
  errorText: {textAlign: 'center'},
  headerContainer: {paddingBottom: 12},
  header: {fontSize: 24, fontWeight: 'bold', padding: 16, paddingBottom: 4},
  lastUpdatedText: {fontSize: 12, paddingHorizontal: 16, paddingBottom: 8},
  offlineBanner: {padding: 8, alignItems: 'center'},
  offlineText: {color: '#000', fontWeight: 'bold'},
  controlsRow: {flexDirection: 'row', gap: 8, paddingHorizontal: 16, marginBottom: 8},
  pillBtn: {paddingHorizontal: 12, paddingVertical: 8, borderRadius: 16},
  voiceRow: {flexDirection: 'row', gap: 8, paddingHorizontal: 16},
  voiceInput: {flex: 1, borderWidth: 1, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6},
  micBtn: {paddingHorizontal: 14, justifyContent: 'center', borderRadius: 8},
  storeRow: {flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12},
  storeChip: {padding: 10, borderRadius: 10, minWidth: 110},
  aisleSection: {marginBottom: 12},
  aisleHeader: {fontSize: 11, fontWeight: 'bold', marginBottom: 6},
  stdRow: {flexDirection: 'row', alignItems: 'center', padding: 12, borderRadius: 10, marginBottom: 6},
  largeRow: {flexDirection: 'row', alignItems: 'center', padding: 18, minHeight: 64, borderRadius: 12, marginBottom: 8},
  cartMatchBtn: {borderWidth: 1, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6},
  checkoutRow: {flexDirection: 'row', gap: 8, marginTop: 8},
  checkoutBtn: {flex: 1, padding: 12, borderRadius: 10, alignItems: 'center'},
});

export default ShoppingListScreen;
