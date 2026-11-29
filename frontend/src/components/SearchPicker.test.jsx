import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SearchPicker from "./SearchPicker.jsx";

const item = { id: 1, title: "Blue Train", cover: "blue.jpg" };

function picker(search, onChange = vi.fn(), selected = []) {
  return render(
    <SearchPicker
      selected={selected}
      onChange={onChange}
      search={search}
      getLabel={(value) => value.title}
      getImage={(value) => value.cover}
      placeholder="placeholder.jpg"
    />,
  );
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("SearchPicker", () => {
  it("searches after two characters and debounce, then supports keyboard selection", async () => {
    vi.useFakeTimers();
    const search = vi.fn().mockResolvedValue([item]);
    const onChange = vi.fn();
    picker(search, onChange);
    const input = screen.getByRole("combobox");

    fireEvent.change(input, { target: { value: "b" } });
    await act(async () => { vi.advanceTimersByTime(400); });
    expect(search).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "bl" } });
    await act(async () => { vi.advanceTimersByTime(299); });
    expect(search).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(1);
      await Promise.resolve();
    });
    expect(search).toHaveBeenCalledWith("bl");
    expect(screen.getByRole("option", { name: /Blue Train/i })).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith([item]);
  });

  it("caches searches and disables input when five favorites are selected", async () => {
    vi.useFakeTimers();
    const search = vi.fn().mockResolvedValue([item]);
    const view = picker(search);
    const input = screen.getByRole("combobox");

    fireEvent.change(input, { target: { value: "blue" } });
    await act(async () => {
      vi.advanceTimersByTime(300);
      await Promise.resolve();
    });
    expect(screen.getByText("Blue Train")).toBeInTheDocument();
    fireEvent.change(input, { target: { value: "" } });
    fireEvent.change(input, { target: { value: "blue" } });
    expect(search).toHaveBeenCalledOnce();

    view.rerender(
      <SearchPicker
        selected={Array.from({ length: 5 }, (_, index) => ({ id: index, title: `Album ${index}` }))}
        onChange={vi.fn()}
        search={search}
        getLabel={(value) => value.title}
        getImage={() => null}
        placeholder="placeholder.jpg"
      />,
    );
    expect(screen.getByRole("combobox")).toBeDisabled();
    expect(screen.getByText("Remove a favorite to search again.")).toBeInTheDocument();
  });
});
