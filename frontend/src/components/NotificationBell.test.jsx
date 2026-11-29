import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

const markAllRead = vi.fn().mockResolvedValue({});
const markRead = vi.fn().mockResolvedValue({});

vi.mock("../context/NotificationContext.jsx", () => ({
  useNotifications: () => ({
    recent: [
      {
        id: 1,
        type: "follow",
        actor: { username: "miles", avatar_url: null },
        target_url: "/users/miles",
        created_at: "2026-01-01T00:00:00Z",
        is_read: false,
      },
    ],
    unreadCount: 3,
    loading: false,
    markRead,
    markAllRead,
  }),
}));

import NotificationBell from "./NotificationBell.jsx";

describe("NotificationBell", () => {
  it("shows the unread badge, recent items and mark-all action", () => {
    render(<MemoryRouter><NotificationBell /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: /Notifications, 3 unread/i }));
    expect(screen.getByText("miles started following you")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See all" })).toHaveAttribute("href", "/notifications");
    fireEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
    expect(markAllRead).toHaveBeenCalledOnce();
  });
});
