import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => {
  const handlers = {};
  const socket = {
    active: true,
    on: vi.fn((name, handler) => { handlers[name] = handler; }),
    connect: vi.fn(),
    disconnect: vi.fn(),
    removeAllListeners: vi.fn(),
  };
  return {
    handlers,
    socket,
    get: vi.fn(),
    refreshSession: vi.fn().mockResolvedValue({}),
  };
});

vi.mock("socket.io-client", () => ({ io: () => mocks.socket }));
vi.mock("../api.js", () => ({
  api: { get: mocks.get, post: vi.fn() },
  getToken: () => "token",
  refreshSession: mocks.refreshSession,
  setToken: vi.fn(),
}));
vi.mock("./AuthContext.jsx", () => ({
  useAuth: () => ({ user: { id: 1, username: "viewer" } }),
}));

import { NotificationProvider, useNotifications } from "./NotificationContext.jsx";

function Probe() {
  const { unreadCount, recent } = useNotifications();
  return <div>{unreadCount}:{recent.map((item) => item.actor.username).join(",")}</div>;
}

describe("NotificationProvider", () => {
  it("applies realtime events and resynchronizes through REST on focus", async () => {
    mocks.get.mockResolvedValue({
      notifications: [],
      unread_count: 0,
      pagination: { has_more: false, next_cursor: null },
    });
    render(
      <MemoryRouter>
        <NotificationProvider><Probe /></NotificationProvider>
      </MemoryRouter>,
    );
    await waitFor(() => expect(mocks.get).toHaveBeenCalledWith("/notifications?limit=5"));
    expect(mocks.socket.connect).toHaveBeenCalled();

    act(() => mocks.handlers["notification:new"]({
      notification: { id: 9, actor: { username: "trane" }, is_read: false },
      unread_count: 1,
    }));
    expect(screen.getByText("1:trane")).toBeInTheDocument();

    fireEvent(window, new Event("focus"));
    await waitFor(() => expect(mocks.get.mock.calls.length).toBeGreaterThanOrEqual(2));

    mocks.socket.active = false;
    act(() => mocks.handlers.connect_error());
    await waitFor(() => expect(mocks.refreshSession).toHaveBeenCalled());
  });
});
