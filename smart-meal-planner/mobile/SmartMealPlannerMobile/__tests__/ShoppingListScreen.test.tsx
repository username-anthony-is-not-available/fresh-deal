import React from 'react';
import {render, fireEvent, waitFor} from '@testing-library/react-native';
import ShoppingListScreen from '../src/screens/ShoppingListScreen';
import * as api from '../src/services/api';

const mockAuthValue = {user: {id: 1, email: 'test@example.com'}};
jest.mock('../src/services/api');
jest.mock('../src/context/AuthContext', () => ({
  useAuth: () => mockAuthValue,
}));
jest.mock('../src/context/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      background: '#fff',
      surface: '#f5f5f5',
      text: '#111',
      textSecondary: '#666',
      primary: '#16a34a',
      accent: '#f59e0b',
      error: '#dc2626',
    },
  }),
}));

describe('ShoppingListScreen SAVR Parity', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (api.getShoppingList as jest.Mock).mockResolvedValue({
      data: {min_cost_stores: null},
      timestamp: Date.now(),
      isOffline: false,
    });
    (api.getOfflineCheckedItems as jest.Mock).mockResolvedValue({});
    (api.toggleOfflineItemChecked as jest.Mock).mockResolvedValue({});
    (api.getNamedLists as jest.Mock).mockResolvedValue([
      {
        id: 10,
        name: 'Weekend BBQ',
        items: [
          {
            id: 101,
            raw_text: '2 L Milk',
            quantity: 2,
            unit: 'L',
            aisle_category: 'Dairy & Eggs',
            is_checked: false,
          },
        ],
      },
    ]);
    (api.compareNamedList as jest.Mock).mockResolvedValue({
      best_store_id: 1,
      stores: [
        {store_id: 1, store_name: 'Maxi', shelf_total: 4.99, unit_price_total: 0.25, is_best: true},
      ],
      items: [
        {
          list_item_id: 101,
          matches_by_store: {
            '1': {recommended: {deal_id: 55, price: 4.99}},
          },
        },
      ],
    });
    (api.cartMatchItem as jest.Mock).mockResolvedValue({});
    (api.sendAssistantVoiceText as jest.Mock).mockResolvedValue({});
  });

  it('renders aisle groups, toggles In-Store Mode, Unit Price, and invokes Voice + Cart Match', async () => {
    const speechAdapter = {
      startListening: (cb: (t: string) => void) => cb('1 dozen eggs'),
    };

    const {getByText, getByTestId} = render(
      <ShoppingListScreen speechAdapter={speechAdapter} />,
    );

    await waitFor(() => expect(getByText('Weekend BBQ')).toBeTruthy());
    expect(getByText('DAIRY & EGGS')).toBeTruthy();
    expect(getByText('2 L Milk')).toBeTruthy();

    fireEvent.press(getByTestId('in-store-mode-toggle'));
    expect(getByText('In-Store Mode: ON')).toBeTruthy();

    fireEvent.press(getByTestId('price-mode-toggle'));
    await waitFor(() =>
      expect(api.compareNamedList).toHaveBeenCalledWith(10, 'unit'),
    );

    fireEvent.press(getByTestId('cart-match-101'));
    await waitFor(() =>
      expect(api.cartMatchItem).toHaveBeenCalledWith(10, {
        source_store_id: 1,
        list_item_id: 101,
        selected_deal_id: 55,
      }),
    );

    fireEvent.press(getByTestId('voice-mic-button'));
    await waitFor(() =>
      expect(api.sendAssistantVoiceText).toHaveBeenCalledWith('1 dozen eggs', 10),
    );
  });
});
