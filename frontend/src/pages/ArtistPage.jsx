import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";
import AlbumGrid from "../components/AlbumGrid.jsx";
import LoadMore from "../components/LoadMore.jsx";

export default function ArtistPage() {
  const { id } = useParams();
  const [artist, setArtist] = useState(null);
  const [error, setError] = useState("");
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setArtist(null);
    setError("");
    api
      .get(`/artists/${id}`)
      .then((data) => !cancelled && setArtist(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const next = await api.get(`/artists/${id}?cursor=${encodeURIComponent(artist.pagination.next_cursor)}`);
      setArtist((current) => ({ ...current, albums: [...current.albums, ...next.albums], pagination: next.pagination }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore(false);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!artist) return <p className="status">Loading...</p>;

  return (
    <>
      <section className="artist-header">
        <img
          src={
            artist.picture ||
            "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' fill='%232c3440'/%3E%3Ccircle cx='50' cy='38' r='18' fill='%23678'/%3E%3Cellipse cx='50' cy='90' rx='32' ry='26' fill='%23678'/%3E%3C/svg%3E"
          }
          alt={artist.name}
        />
        <div>
          <p className="muted small">ARTIST</p>
          <h1>{artist.name}</h1>
          {artist.fans != null && (
            <p className="muted">
              {artist.fans.toLocaleString("en-US")} fans on Deezer
            </p>
          )}
        </div>
      </section>
      <section className="section">
        <h2 className="section-title">Albums &amp; EPs</h2>
        <AlbumGrid albums={artist.albums} />
        <LoadMore pagination={artist.pagination} loading={loadingMore} onClick={loadMore} />
      </section>
    </>
  );
}
