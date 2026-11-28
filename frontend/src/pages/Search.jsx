import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import AlbumGrid from "../components/AlbumGrid.jsx";
import Avatar from "../components/Avatar.jsx";
import LoadMore from "../components/LoadMore.jsx";

export default function Search() {
  const [searchParams] = useSearchParams();
  const query = searchParams.get("q") || "";
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [loadingMore, setLoadingMore] = useState("");

  useEffect(() => {
    if (!query) return;
    let cancelled = false;
    setResults(null);
    setError("");
    const q = encodeURIComponent(query);
    Promise.allSettled([
      api.get(`/albums/search?q=${q}`),
      api.get(`/artists/search?q=${q}`),
      api.get(`/users/search?q=${q}`),
    ])
      .then(([albumResult, artistResult, userResult]) => {
        if (cancelled) return;
        if (userResult.status === "rejected") throw userResult.reason;
        const empty = { pagination: { next_cursor: null, has_more: false } };
        const albumData = albumResult.status === "fulfilled" ? albumResult.value : { ...empty, albums: [] };
        const artistData = artistResult.status === "fulfilled" ? artistResult.value : { ...empty, artists: [] };
        const userData = userResult.value;
        if (albumResult.status === "rejected" || artistResult.status === "rejected") {
          setError("Deezer is temporarily unavailable. User results are still available.");
        }
          setResults({
            albums: albumData.albums,
            artists: artistData.artists,
            users: userData.users,
            pagination: {
              albums: albumData.pagination,
              artists: artistData.pagination,
              users: userData.pagination,
            },
          });
      })
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [query]);

  async function loadMore(type) {
    setLoadingMore(type);
    try {
      const cursor = results.pagination[type].next_cursor;
      const q = encodeURIComponent(query);
      const path = type === "albums" ? "/albums/search" : type === "artists" ? "/artists/search" : "/users/search";
      const data = await api.get(`${path}?q=${q}&cursor=${encodeURIComponent(cursor)}`);
      setResults((current) => ({
        ...current,
        [type]: [...current[type], ...data[type]],
        pagination: { ...current.pagination, [type]: data.pagination },
      }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore("");
    }
  }

  if (!query)
    return <p className="status">Type something in the search bar.</p>;

  return (
    <>
      <h1 className="page-title">Results for “{query}”</h1>
      {error && <p className="error">{error}</p>}
      {!results && !error && <p className="status">Searching...</p>}
      {results && (
        <>
          <section className="section">
            <h2 className="section-title">People</h2>
            {results.users.length ? (
              <div className="user-list">
                {results.users.map((person) => (
                  <Link key={person.id} to={`/users/${person.username}`} className="user-list-item">
                    <Avatar user={person} size="md" /><strong>{person.username}</strong>
                  </Link>
                ))}
              </div>
            ) : <p className="muted">No users found.</p>}
            <LoadMore pagination={results.pagination.users} loading={loadingMore === "users"} onClick={() => loadMore("users")} />
          </section>
          <section className="section">
            <h2 className="section-title">Artists</h2>
            {results.artists.length ? (
              <div className="artist-row">
                {results.artists.map((artist) => (
                  <Link
                    key={artist.id}
                    to={`/artists/${artist.id}`}
                    className="artist-card"
                  >
                    <img
                      src={
                        artist.picture ||
                        "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' fill='%232c3440'/%3E%3Ccircle cx='50' cy='38' r='18' fill='%23678'/%3E%3Cellipse cx='50' cy='90' rx='32' ry='26' fill='%23678'/%3E%3C/svg%3E"
                      }
                      alt={artist.name}
                      loading="lazy"
                    />
                    <span>{artist.name}</span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="muted">No artists found.</p>
            )}
            <LoadMore pagination={results.pagination.artists} loading={loadingMore === "artists"} onClick={() => loadMore("artists")} />
          </section>
          <section className="section">
            <h2 className="section-title">Albums</h2>
            <AlbumGrid albums={results.albums} empty="No albums found." />
            <LoadMore pagination={results.pagination.albums} loading={loadingMore === "albums"} onClick={() => loadMore("albums")} />
          </section>
        </>
      )}
    </>
  );
}
