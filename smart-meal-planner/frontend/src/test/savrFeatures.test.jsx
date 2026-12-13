import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key, fallback) => (typeof fallback === 'string' ? fallback : key),
    i18n: { language: 'en', changeLanguage: vi.fn() },
  }),
}));

const toastMock = vi.hoisted(() => {
  const fn = vi.fn(() => 'toast-id');
  fn.success = vi.fn();
  fn.error = vi.fn();
  fn.loading = vi.fn(() => 'toast-id');
  return fn;
});
vi.mock('react-hot-toast', () => ({ default: toastMock, toast: toastMock }));

vi.mock('../services/shoppingListService', () => ({
  default: {
    getNearbyStores: vi.fn(),
    getLists: vi.fn(),
    createList: vi.fn(),
    updateList: vi.fn(),
    addItems: vi.fn(),
    updateItem: vi.fn(),
    compareList: vi.fn(),
    cartMatch: vi.fn(),
    completeTrip: vi.fn(),
    getSavingsSummary: vi.fn(),
    reportItemMatch: vi.fn(),
    chatAssistant: vi.fn(),
    importPhoto: vi.fn(),
    getCheckoutLink: vi.fn(),
    shareList: vi.fn(),
    getCollaborators: vi.fn(),
    removeCollaborator: vi.fn(),
    getEventsUrl: vi.fn(() => 'http://localhost:8000/api/lists/1/events'),
  },
}));

vi.mock('../services/api', () => ({
  default: { get: vi.fn(), post: vi.fn(), delete: vi.fn(), patch: vi.fn() },
  GUEST_TOKEN_KEY: 'fresh_deal_guest_token',
  getOrCreateGuestToken: () => 'guest-test-tok',
}));

import api from '../services/api';
import shoppingListService from '../services/shoppingListService';
import AuthContext from '../context/AuthContext';
import HomePage from '../pages/HomePage';
import StoreSelectorModal from '../components/StoreSelectorModal';
import IngredientPriceComparison from '../components/IngredientPriceComparison';
import SavingsBadge from '../components/SavingsBadge';
import AssistantDrawer from '../components/AssistantDrawer';
import CheckoutHandoffModal from '../components/CheckoutHandoffModal';
import ShareListModal from '../components/ShareListModal';

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
});

describe('SAVR Parity Web Features', () => {
  it('renders StoreSelectorModal with List and Map views and enforces max 5 stores', () => {
    const stores = [1, 2, 3, 4, 5, 6].map((i) => ({
      id: i,
      name: `Store ${i}`,
      chain: `Chain${i}`,
      postal_code: 'H4T1V6',
      latitude: 45.49 + i * 0.01,
      longitude: -73.68 + i * 0.01,
      distance_km: i * 0.5,
    }));
    const onApply = vi.fn();
    render(
      <StoreSelectorModal
        isOpen
        onClose={vi.fn()}
        stores={stores}
        selectedStoreIds={[1, 2, 3, 4, 5]}
        onApply={onApply}
      />
    );

    expect(screen.getByText('5/5 selected')).toBeInTheDocument();
    // 6th store should be disabled
    expect(screen.getByText('Store 6').closest('button')).toBeDisabled();

    // Switch to Map View
    fireEvent.click(screen.getByText('Map View'));
    expect(screen.getByTestId('store-map-view')).toBeInTheDocument();
    expect(screen.getByText('Chain1')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Apply (5)'));
    expect(onApply).toHaveBeenCalledWith([1, 2, 3, 4, 5]);
  });

  it('renders IngredientPriceComparison SAVR matrix with Best badge, unit toggle, SKU swap, Cart Match, and Report Issue', () => {
    const onPriceModeChange = vi.fn();
    const onSwapSku = vi.fn();
    const onCartMatch = vi.fn();
    const onReportIssue = vi.fn();

    const savrComparison = {
      list_id: 1,
      price_mode: 'shelf',
      best_store_id: 1,
      stores: [
        { store_id: 1, store_name: 'Maxi', chain: 'Maxi', shelf_total: 4.5, unit_price_total: 0.23, is_best: true },
        { store_id: 2, store_name: 'IGA', chain: 'IGA', shelf_total: 5.49, unit_price_total: 0.27, is_best: false },
      ],
      items: [
        {
          list_item_id: 10,
          raw_text: '2 L milk',
          normalized_name: 'milk',
          quantity: 1,
          unit: 'ea',
          aisle_category: 'Dairy & Eggs',
          is_checked: false,
          matches_by_store: {
            1: {
              selected_deal_id: 101,
              recommended: { deal_id: 101, name: 'Quebon Milk 2L', price: 4.5, unit_price_per_100: 0.23, package_size_unit: 'ml' },
              alternatives: [{ deal_id: 102, name: 'Natrel Milk 2L', price: 6.0, unit_price_per_100: 0.3, package_size_unit: 'ml' }],
            },
            2: {
              selected_deal_id: 201,
              recommended: { deal_id: 201, name: 'Natrel Milk 2L', price: 5.49, unit_price_per_100: 0.27, package_size_unit: 'ml' },
              alternatives: [],
            },
          },
        },
      ],
    };

    render(
      <IngredientPriceComparison
        savrComparison={savrComparison}
        priceMode="shelf"
        onPriceModeChange={onPriceModeChange}
        onSwapSku={onSwapSku}
        onCartMatch={onCartMatch}
        onReportIssue={onReportIssue}
      />
    );

    expect(screen.getByText('Best')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Unit Price'));
    expect(onPriceModeChange).toHaveBeenCalledWith('unit');

    fireEvent.change(screen.getByLabelText('Swap SKU for 2 L milk at Maxi'), {
      target: { value: '102' },
    });
    expect(onSwapSku).toHaveBeenCalledWith(10, 1, 102);

    fireEvent.click(screen.getAllByText('Cart Match')[0]);
    expect(onCartMatch).toHaveBeenCalledWith(1, 10, 101);

    fireEvent.click(screen.getAllByLabelText('Report Issue')[0]);
    expect(onReportIssue).toHaveBeenCalledWith(101, 10);
  });

  it('supports guest comparison flow on HomePage without login', async () => {
    api.get.mockResolvedValue({ last_scraped_at: null, total_active_deals: 12 });
    shoppingListService.getNearbyStores.mockResolvedValue([
      { id: 1, name: 'Maxi', chain: 'Maxi', postal_code: 'H4T1V6', latitude: 45.49, longitude: -73.68 },
    ]);
    shoppingListService.createList.mockResolvedValue({ id: 77, name: 'Quick Compare Basket' });
    shoppingListService.compareList.mockResolvedValue({
      list_id: 77,
      price_mode: 'shelf',
      best_store_id: 1,
      stores: [{ store_id: 1, store_name: 'Maxi', chain: 'Maxi', shelf_total: 4.5, unit_price_total: 0.23, is_best: true }],
      items: [],
    });

    render(
      <AuthContext.Provider value={{ user: null, isGuest: true }}>
        <MemoryRouter>
          <HomePage />
        </MemoryRouter>
      </AuthContext.Provider>
    );

    const textarea = screen.getByPlaceholderText(/Paste or type items/i);
    fireEvent.change(textarea, { target: { value: '2 L milk' } });
    await act(async () => fireEvent.click(screen.getByText('Compare Prices')));

    await waitFor(() => expect(shoppingListService.createList).toHaveBeenCalled());
    expect(shoppingListService.compareList).toHaveBeenCalledWith(77, expect.any(Object));
    expect(screen.getAllByText('Best')[0]).toBeInTheDocument();
  });

  it('renders cumulative SavingsBadge, AssistantDrawer, CheckoutHandoffModal, and guest Share prompt', async () => {
    shoppingListService.chatAssistant.mockResolvedValue({
      reply: 'Added eggs!',
      language: 'en',
      intent: 'add_items',
      affected_list_id: 5,
      parsed_items: [{ id: 1 }],
    });
    shoppingListService.getCheckoutLink.mockResolvedValue({
      provider: 'instacart',
      url: 'https://connect.dev.instacart.tools/list/1',
      cached: false,
      fallback_text: '2 L milk',
      line_items_count: 1,
    });

    render(
      <MemoryRouter>
        <div>
          <SavingsBadge totalSavedCents={1450} />
          <AssistantDrawer isOpen onClose={vi.fn()} activeListId={5} onListUpdated={vi.fn()} />
          <CheckoutHandoffModal isOpen onClose={vi.fn()} listId={5} selectedStoreId={1} />
          <ShareListModal isOpen onClose={vi.fn()} listId={5} isGuest />
        </div>
      </MemoryRouter>
    );

    expect(screen.getByTestId('cumulative-savings-badge')).toHaveTextContent('Total Saved: $14.50');
    expect(screen.getByText('Create a Free Account to Share')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Ask or paste items...'), {
      target: { value: 'add eggs' },
    });
    await act(async () => fireEvent.submit(screen.getByPlaceholderText('Ask or paste items...').closest('form')));
    await waitFor(() => expect(screen.getByText('Added eggs!')).toBeInTheDocument());

    await act(async () => fireEvent.click(screen.getByText('Instacart')));
    await waitFor(() => expect(screen.getByText('Open Store')).toBeInTheDocument());
  });
});
