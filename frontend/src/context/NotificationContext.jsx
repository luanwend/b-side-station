import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { io } from "socket.io-client";
import { api, getToken, refreshSession, setToken } from "../api.js";
import { useAuth } from "./AuthContext.jsx";

const NotificationContext = createContext(null);

function upsertRecent(current, notification) {
  return [notification, ...current.filter((item) => item.id !== notification.id)].slice(0, 5);
}

export function NotificationProvider({ children }) {
  const { user } = useAuth();
  const location = useLocation();
  const [recent, setRecent] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [lastEvent, setLastEvent] = useState(null);
  const sequence = useRef(0);

  const publish = useCallback((type, payload) => {
    sequence.current += 1;
    setLastEvent({ type, payload, sequence: sequence.current });
  }, []);

  const refresh = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const data = await api.get("/notifications?limit=5");
      setRecent(data.notifications);
      setUnreadCount(data.unread_count);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (!user) {
      setRecent([]);
      setUnreadCount(0);
    }
    return undefined;
  }, [user]);

  useEffect(() => {
    if (!user) return undefined;

    const socket = io("/notifications", {
      autoConnect: false,
      auth: (callback) => callback({ token: getToken() }),
    });
    let refreshing = false;

    socket.on("notification:new", (payload) => {
      setRecent((items) => upsertRecent(items, payload.notification));
      setUnreadCount(payload.unread_count);
      publish("new", payload);
    });
    socket.on("notification:removed", (payload) => {
      setRecent((items) => items.filter((item) => item.id !== payload.id));
      setUnreadCount(payload.unread_count);
      publish("removed", payload);
    });
    socket.on("notification:read", (payload) => {
      setRecent((items) =>
        items.map((item) =>
          item.id === payload.id
            ? { ...item, is_read: true, read_at: payload.read_at }
            : item,
        ),
      );
      setUnreadCount(payload.unread_count);
      publish("read", payload);
    });
    socket.on("notifications:read-all", (payload) => {
      setRecent((items) =>
        items.map((item) => ({ ...item, is_read: true, read_at: payload.read_at })),
      );
      setUnreadCount(0);
      publish("read-all", payload);
    });

    async function renewAndReconnect() {
      if (refreshing) return;
      refreshing = true;
      try {
        await refreshSession();
        socket.connect();
      } catch {
        setToken(null);
        window.dispatchEvent(new Event("auth:logout"));
      } finally {
        refreshing = false;
      }
    }

    socket.on("connect_error", () => {
      if (!socket.active) renewAndReconnect();
    });
    socket.on("disconnect", (reason) => {
      if (reason === "io server disconnect") renewAndReconnect();
    });
    socket.connect();

    return () => {
      socket.removeAllListeners();
      socket.disconnect();
    };
  }, [publish, user]);

  useEffect(() => {
    if (!user) return undefined;
    const sync = () => refresh().catch(() => {});
    window.addEventListener("focus", sync);
    return () => window.removeEventListener("focus", sync);
  }, [refresh, user]);

  useEffect(() => {
    if (user) refresh().catch(() => {});
  }, [location.pathname, refresh, user]);

  async function markRead(notification) {
    if (notification.is_read) return notification;
    const data = await api.post(`/notifications/${notification.id}/read`);
    setRecent((items) =>
      items.map((item) =>
        item.id === notification.id ? data.notification : item,
      ),
    );
    setUnreadCount(data.unread_count);
    return data.notification;
  }

  async function markAllRead() {
    const data = await api.post("/notifications/read-all");
    setRecent((items) =>
      items.map((item) => ({ ...item, is_read: true, read_at: data.read_at })),
    );
    setUnreadCount(0);
    return data;
  }

  return (
    <NotificationContext.Provider
      value={{
        recent,
        unreadCount,
        loading,
        lastEvent,
        refresh,
        markRead,
        markAllRead,
      }}
    >
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  return useContext(NotificationContext);
}
