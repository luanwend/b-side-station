import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import LoadMore from "../components/LoadMore.jsx";
import ReviewCard from "../components/ReviewCard.jsx";

export default function Feed() {
  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load(cursor, append = false) {
    setLoading(true);
    setError("");
    try {
      const suffix = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
      const data = await api.get(`/feed${suffix}`);
      setItems((current) => (append ? [...current, ...data.activities] : data.activities));
      setPagination(data.pagination);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  return (
    <>
      <h1 className="page-title">Friends activity</h1>
      {error && <p className="error">{error}</p>}
      {loading && !items.length && <p className="status">Loading activity...</p>}
      {!loading && !items.length && !error && (
        <p className="notice">Follow people from their profile or find them in <Link to="/search">Search</Link>.</p>
      )}
      {items.map((review) => <ReviewCard key={`${review.id}-${review.updated_at}`} review={review} showAlbum />)}
      <LoadMore pagination={pagination} loading={loading} onClick={() => load(pagination.next_cursor, true)} />
    </>
  );
}
