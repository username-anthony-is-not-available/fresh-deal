import api from './api';

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

const shoppingListService = {
  getNearbyStores: (params = {}) => api.get('/stores/nearby', { params }),
  getLists: (includeArchived = false) =>
    api.get('/lists', { params: { include_archived: includeArchived } }),
  getList: (listId) => api.get(`/lists/${listId}`),
  createList: (payload) => api.post('/lists', payload),
  updateList: (listId, payload) => api.patch(`/lists/${listId}`, payload),
  deleteList: (listId) => api.delete(`/lists/${listId}`),
  addItems: (listId, payload) => api.post(`/lists/${listId}/items`, payload),
  updateItem: (listId, itemId, payload) =>
    api.patch(`/lists/${listId}/items/${itemId}`, payload),
  deleteItem: (listId, itemId) => api.delete(`/lists/${listId}/items/${itemId}`),
  compareList: (listId, { priceMode = 'shelf', storeIds = [], dietary = [] } = {}) =>
    api.get(`/lists/${listId}/compare`, {
      params: {
        price_mode: priceMode,
        ...(storeIds.length ? { store_ids: storeIds } : {}),
        ...(dietary.length ? { dietary } : {}),
      },
      paramsSerializer: { indexes: null },
    }),
  cartMatch: (listId, payload) => api.post(`/lists/${listId}/cart-match`, payload),
  completeTrip: (listId, payload) => api.post(`/lists/${listId}/complete-trip`, payload),
  getSavingsSummary: () => api.get('/savings/summary'),
  reportItemMatch: (payload) => api.post('/feedback/item-match', payload),
  getItemMatchReports: () => api.get('/feedback/item-match'),
  chatAssistant: (payload) => api.post('/assistant/chat', payload),
  importPhoto: (listId, file, language = 'en') => {
    const formData = new FormData();
    formData.append('file', file);
    if (language) formData.append('language', language);
    return api.post(`/lists/${listId}/import-photo`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  getCheckoutLink: (listId, payload) => api.post(`/lists/${listId}/checkout-link`, payload),
  shareList: (listId, role = 'editor') => api.post(`/lists/${listId}/share`, { role }),
  joinSharedList: (inviteToken) => api.post(`/lists/join/${inviteToken}`),
  getCollaborators: (listId) => api.get(`/lists/${listId}/collaborators`),
  removeCollaborator: (listId, collabId) =>
    api.delete(`/lists/${listId}/collaborators/${collabId}`),
  getEventsUrl: (listId) => `${BASE_URL}/lists/${listId}/events`,
};

export default shoppingListService;
