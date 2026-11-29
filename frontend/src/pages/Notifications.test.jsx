import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

const first = {
  id: 2,
  type: "follow",
  actor: { username: "alice", avatar_url: null },
  target_url: "/users/alice",
  created_at: "2026-01-02T00:00:00Z",
  is_read: false,
};
const second = { ...first, id: 1, actor: { username: "bob", avatar_url: null }, target_url: "/users/bob" };
const { get } = vi.hoisted(() => ({ get: vi.fn() }));

vi.mock("../api.js", () => ({ api: { get } }));
vi.mock("../context/NotificationContext.jsx", () => ({
  useNotifications: () => ({
    lastEvent: null,
    unreadCount: 1,
    markRead: vi.fn().mockResolvedValue({ ...first, is_read: true }),
    markAllRead: vi.fn().mockResolvedValue({ read_at: "2026-01-03T00:00:00Z" }),
  }),
}));

import Notifications from "./Notifications.jsx";

describe("Notifications page", () => {
  it("loads the history and another cursor page", async () => {
    get
      .mockResolvedValueOnce({ notifications: [first], pagination: { has_more: true, next_cursor: "next" } })
      .mockResolvedValueOnce({ notifications: [second], pagination: { has_more: false, next_cursor: null } });
    render(<MemoryRouter><Notifications /></MemoryRouter>);
    expect(await screen.findByText("alice started following you")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() => expect(screen.getByText("bob started following you")).toBeInTheDocument());
    expect(get).toHaveBeenLastCalledWith("/notifications?cursor=next");
  });
});
