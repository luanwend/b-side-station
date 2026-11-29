import { useEffect, useId, useMemo, useRef, useState } from "react";

export default function SearchPicker({
  selected,
  onChange,
  search,
  getLabel,
  getImage,
  placeholder,
  searchPlaceholder = "Search...",
  round = false,
  max = 5,
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const listId = useId();
  const inputRef = useRef(null);
  const cache = useRef(new Map());
  const requestId = useRef(0);
  const searchRef = useRef(search);
  searchRef.current = search;
  const full = selected.length >= max;

  const available = useMemo(
    () => results.filter((item) => !selected.some((picked) => picked.id === item.id)),
    [results, selected],
  );

  useEffect(() => {
    const trimmed = query.trim();
    const key = trimmed.toLocaleLowerCase();
    requestId.current += 1;
    const currentRequest = requestId.current;

    if (trimmed.length < 2 || full) {
      setResults([]);
      setSearching(false);
      setError("");
      setOpen(false);
      setActiveIndex(-1);
      return undefined;
    }

    setOpen(true);
    setError("");
    if (cache.current.has(key)) {
      setResults(cache.current.get(key));
      setSearching(false);
      setActiveIndex(-1);
      return undefined;
    }

    setSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const nextResults = await searchRef.current(trimmed);
        if (requestId.current !== currentRequest) return;
        cache.current.set(key, nextResults);
        setResults(nextResults);
        setActiveIndex(-1);
      } catch (err) {
        if (requestId.current !== currentRequest) return;
        setResults([]);
        setError(err.message);
      } finally {
        if (requestId.current === currentRequest) setSearching(false);
      }
    }, 300);

    return () => window.clearTimeout(timer);
  }, [full, query]);

  function add(item) {
    if (full || selected.some((picked) => picked.id === item.id)) return;
    onChange([...selected, item]);
    setQuery("");
    setResults([]);
    setOpen(false);
    setActiveIndex(-1);
    window.setTimeout(() => inputRef.current?.focus(), 0);
  }

  function remove(id) {
    onChange(selected.filter((item) => item.id !== id));
  }

  function handleKeys(event) {
    if (event.key === "Escape") {
      setOpen(false);
      setActiveIndex(-1);
      return;
    }
    if (!available.length) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => (index + 1) % available.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => (index <= 0 ? available.length - 1 : index - 1));
    } else if (event.key === "Enter" && open && activeIndex >= 0) {
      event.preventDefault();
      add(available[activeIndex]);
    }
  }

  return (
    <div className="picker">
      <div className="picker-selected">
        {selected.map((item) => (
          <div key={item.id} className="picker-chip">
            <img src={getImage(item) || placeholder} alt="" className={round ? "round" : ""} />
            <span>{getLabel(item)}</span>
            <button type="button" onClick={() => remove(item.id)} aria-label={`Remove ${getLabel(item)}`}>
              ×
            </button>
          </div>
        ))}
        {!selected.length && <p className="muted">Nothing picked yet.</p>}
      </div>
      <p className="muted small">{selected.length}/{max} picked</p>

      <div className="picker-combobox">
        <input
          ref={inputRef}
          type="search"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={activeIndex >= 0 ? `${listId}-option-${activeIndex}` : undefined}
          placeholder={full ? "Maximum reached" : searchPlaceholder}
          value={query}
          disabled={full}
          onChange={(event) => setQuery(event.target.value)}
          onFocus={() => query.trim().length >= 2 && setOpen(true)}
          onKeyDown={handleKeys}
        />
        {searching && <span className="picker-spinner" role="status">Searching...</span>}
      </div>
      {!full && query.trim().length === 1 && <p className="muted small picker-hint">Type at least 2 characters.</p>}
      {full && <p className="muted small picker-hint">Remove a favorite to search again.</p>}
      {error && <p className="error">{error}</p>}

      {open && !searching && query.trim().length >= 2 && (
        <ul className="picker-results" id={listId} role="listbox">
          {!available.length && !error && <li className="picker-no-results">No results found.</li>}
          {available.map((item, index) => (
            <li
              key={item.id}
              id={`${listId}-option-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              className={index === activeIndex ? "active" : ""}
              onMouseDown={(event) => {
                event.preventDefault();
                add(item);
              }}
              onMouseEnter={() => setActiveIndex(index)}
            >
              <img src={getImage(item) || placeholder} alt="" className={round ? "round" : ""} />
              <span>{getLabel(item)}</span>
              <span className="muted small">Select</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
