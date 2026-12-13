import axios from 'axios';

const API_URL = 'http://localhost:8000';
const GUEST_TOKEN_KEY = 'fresh_deal_guest_token';

const register = (
    email,
    password,
    postal_code,
    household_size,
    dietary_preferences,
    extra = {}
) => {
    const guest_session_token = localStorage.getItem(GUEST_TOKEN_KEY) || undefined;
    return axios.post(`${API_URL}/auth/register`, {
        email,
        password,
        postal_code,
        household_size,
        dietary_preferences,
        ...(guest_session_token ? { guest_session_token } : {}),
        ...extra,
    });
};

const login = (email, password) => {
    const params = new URLSearchParams();
    params.append('username', email);
    params.append('password', password);
    return axios.post(`${API_URL}/auth/login/access-token`, params, {
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded'
        }
    });
};

const migrateGuestSession = (accessToken, guestToken) => {
    if (!accessToken || !guestToken) return Promise.resolve(null);
    return axios.post(
        `${API_URL}/auth/migrate-guest`,
        { guest_session_token: guestToken },
        { headers: { Authorization: `Bearer ${accessToken}` } }
    );
};

const logout = () => {
    localStorage.removeItem('user');
};

const getCurrentUser = () => {
    return JSON.parse(localStorage.getItem('user'));
};

export default {
    register,
    login,
    migrateGuestSession,
    logout,
    getCurrentUser
};
