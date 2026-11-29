import { useNavigate } from "react-router-dom";
import Avatar from "./Avatar.jsx";
import { formatDate } from "../utils.js";

function messageFor(notification) {
  const username = notification.actor.username;
  const album = notification.review?.album?.title;
  if (notification.type === "follow") return `${username} started following you`;
  if (notification.type === "review_like") return `${username} liked your review of ${album}`;
  return `${username} replied to your review of ${album}`;
}

export default function NotificationItem({ notification, onRead, compact = false }) {
  const navigate = useNavigate();

  async function open(event) {
    event.preventDefault();
    try {
      await onRead(notification);
    } finally {
      navigate(notification.target_url);
    }
  }

  return (
    <a
      href={notification.target_url}
      className={`notification-item${notification.is_read ? "" : " unread"}${compact ? " compact" : ""}`}
      onClick={open}
    >
      <Avatar user={notification.actor} size="sm" />
      <span className="notification-copy">
        <span>{messageFor(notification)}</span>
        <span className="muted small">{formatDate(notification.created_at)}</span>
      </span>
      {!notification.is_read && <span className="notification-unread-dot" aria-label="Unread" />}
    </a>
  );
}
