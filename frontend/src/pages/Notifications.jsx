import { useEffect, useState } from "react";
import { api } from "../api.js";
import LoadMore from "../components/LoadMore.jsx";
import NotificationItem from "../components/NotificationItem.jsx";
import { useNotifications } from "../context/NotificationContext.jsx";

export default function Notifications() {
  const { lastEvent, markRead, markAllRead, unreadCount } = useNotifications();
  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/notifications")
      .then((data) => {
        setItems(data.notifications);
        setPagination(data.pagination);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!lastEvent) return;
    const { type, payload } = lastEvent;
    if (type === "new") {
      setItems((current) => [payload.notification, ...current.filter((item) => item.id !== payload.notification.id)]);
    } else if (type === "removed") {
      setItems((current) => current.filter((item) => item.id !== payload.id));
    } else if (type === "read") {
      setItems((current) => current.map((item) => item.id === payload.id ? { ...item, is_read: true, read_at: payload.read_at } : item));
    } else if (type === "read-all") {
      setItems((current) => current.map((item) => ({ ...item, is_read: true, read_at: payload.read_at })));
    }
  }, [lastEvent]);

  async function loadMore() {
    setLoadingMore(true);
    setError("");
    try {
      const data = await api.get(`/notifications?cursor=${encodeURIComponent(pagination.next_cursor)}`);
      setItems((current) => [...current, ...data.notifications.filter((next) => !current.some((item) => item.id === next.id))]);
      setPagination(data.pagination);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore(false);
    }
  }

  async function readOne(notification) {
    const updated = await markRead(notification);
    setItems((current) => current.map((item) => item.id === updated.id ? updated : item));
  }

  async function readAll() {
    const data = await markAllRead();
    setItems((current) => current.map((item) => ({ ...item, is_read: true, read_at: data.read_at })));
  }

  if (loading) return <p className="status">Loading notifications...</p>;

  return (
    <section className="notifications-page">
      <div className="notifications-title-row">
        <h1 className="page-title">Notifications</h1>
        {unreadCount > 0 && <button type="button" className="btn btn-small" onClick={readAll}>Mark all as read</button>}
      </div>
      {error && <p className="error">{error}</p>}
      {!items.length && <div className="panel empty-state"><p>No notifications yet.</p><p className="muted">New followers, likes and replies will appear here.</p></div>}
      <div className="notification-list">
        {items.map((notification) => <NotificationItem key={notification.id} notification={notification} onRead={readOne} />)}
      </div>
      <LoadMore pagination={pagination} loading={loadingMore} onClick={loadMore} />
    </section>
  );
}
