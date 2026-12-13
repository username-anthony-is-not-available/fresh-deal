import React, { createContext, useState, useEffect, useContext } from "react";
import authService from "../services/authService";
import { getOrCreateGuestToken, GUEST_TOKEN_KEY } from "../services/api";

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [guestToken, setGuestToken] = useState(() => getOrCreateGuestToken());

  useEffect(() => {
    const currentUser = authService.getCurrentUser();
    if (currentUser) {
      setUser(currentUser);
    }
  }, []);

  const migrateGuestSession = async (accessToken) => {
    const existingGuest = localStorage.getItem(GUEST_TOKEN_KEY);
    if (existingGuest && accessToken) {
      try {
        await authService.migrateGuestSession(accessToken, existingGuest);
        localStorage.removeItem(GUEST_TOKEN_KEY);
        setGuestToken(null);
      } catch (e) {
        console.warn("Guest session migration skipped:", e);
      }
    }
  };

  const login = async (email, password) => {
    const response = await authService.login(email, password);
    if (response.data.access_token) {
      localStorage.setItem("user", JSON.stringify(response.data));
      setUser(response.data);
      await migrateGuestSession(response.data.access_token);
    }
    return response;
  };

  const logout = () => {
    authService.logout();
    setUser(null);
    setGuestToken(getOrCreateGuestToken());
  };

  const register = async (
    email,
    password,
    postal_code,
    household_size,
    dietary_preferences
  ) => {
    const res = await authService.register(
      email,
      password,
      postal_code,
      household_size,
      dietary_preferences
    );
    localStorage.removeItem(GUEST_TOKEN_KEY);
    return res;
  };

  const currentUser = user;
  const isGuest = !user;

  return (
    <AuthContext.Provider
      value={{
        user,
        currentUser,
        guestToken,
        isGuest,
        ensureGuestToken: getOrCreateGuestToken,
        migrateGuestSession,
        login,
        logout,
        register,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);

export default AuthContext;
