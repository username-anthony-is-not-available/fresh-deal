import axios from 'axios';
import { showErrorToast } from '../utils/toast';

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';
export const GUEST_TOKEN_KEY = 'fresh_deal_guest_token';

export function getOrCreateGuestToken() {
  let token = localStorage.getItem(GUEST_TOKEN_KEY);
  if (!token) {
    const rand =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `guest-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    token = rand;
    localStorage.setItem(GUEST_TOKEN_KEY, token);
  }
  return token;
}

const api = axios.create({
  baseURL: BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use(
  (config) => {
    const user = JSON.parse(localStorage.getItem('user'));
    if (user && user.access_token) {
      config.headers['Authorization'] = `Bearer ${user.access_token}`;
    } else {
      config.headers['X-Guest-Session-Token'] = getOrCreateGuestToken();
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

api.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const { config, response } = error;
    const originalRequest = config;

    // Retry logic for 5xx server errors
    if (response && response.status >= 500 && !originalRequest._retry) {
      originalRequest._retry = true;
      showErrorToast('A server error occurred, retrying the request...');
      return new Promise((resolve) => {
        setTimeout(() => resolve(api(originalRequest)), 1000);
      });
    }

    const errorMessage =
      error.response?.data?.detail ||
      'An unexpected error occurred. Please try again.';

    showErrorToast(errorMessage);

    return Promise.reject(error);
  }
);

export default api;
