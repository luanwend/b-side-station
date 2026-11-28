export default function LoadMore({ pagination, loading, onClick }) {
  if (!pagination?.has_more) return null;
  return (
    <div className="load-more">
      <button type="button" className="btn" disabled={loading} onClick={onClick}>
        {loading ? "Loading..." : "Load more"}
      </button>
    </div>
  );
}
