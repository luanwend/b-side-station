import { createContext, useContext, useEffect, useState } from "react";
import { api, refreshSession, setToken } from "../api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Restore the session from the protected refresh cookie. Access tokens stay
  // only in memory and disappear when the tab is closed.
  useEffect(() => {
    refreshSession()
      .then((data) => setUser(data.user))
      .catch(() => {
        setToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  // api.js fires this event when the token expires.
  useEffect(() => {
    const handleLogout = () => setUser(null);
    window.addEventListener("auth:logout", handleLogout);
    return () => window.removeEventListener("auth:logout", handleLogout);
  }, []);

  async function login(username, password) {
    const data = await api.post("/auth/login", { username, password });
    setToken(data.token);
    setUser(data.user);
  }

  async function register(username, email, password) {
    const data = await api.post("/auth/register", {
      username,
      email,
      password,
    });
    setToken(data.token);
    setUser(data.user);
  }

  async function logout() {
    setUser(null);
    await api.logoutSession().catch(() => {});
  }

  function updateUser(nextUser) {
    setUser((current) => ({ ...current, ...nextUser }));
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
