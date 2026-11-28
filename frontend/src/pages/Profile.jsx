import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import AlbumGrid from "../components/AlbumGrid.jsx";
import Avatar from "../components/Avatar.jsx";
import LoadMore from "../components/LoadMore.jsx";
import ReviewCard from "../components/ReviewCard.jsx";

const TABS = [
  { key: "reviews", label: "Reviews" },
  { key: "likes", label: "Likes" },
  { key: "shelf", label: "Shelf" },
  { key: "followers", label: "Followers" },
  { key: "following", label: "Following" },
];

export default function Profile() {
  const { username } = useParams();
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("reviews");
  const [tabData, setTabData] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const requestVersion = useRef(0);

  useEffect(() => {
    let cancelled = false;
    setProfile(null);
    setError("");
    setTab("reviews");
    api.get("/users/" + username)
      .then((data) => !cancelled && setProfile(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => { cancelled = true; };
  }, [username]);

  async function loadTab(activeTab, cursor, append = false) {
    const version = append ? requestVersion.current : ++requestVersion.current;
    try {
      const suffix = cursor ? "?cursor=" + encodeURIComponent(cursor) : "";
      const data = await api.get("/users/" + username + "/" + activeTab + suffix);
      if (version !== requestVersion.current) return;
      const items = data.reviews || data.albums || data.users || [];
      setTabData((current) => ({
        tab: activeTab,
        items: append ? [...(current?.items || []), ...items] : items,
        pagination: data.pagination,
      }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore(false);
    }
  }

  useEffect(() => {
    setTabData(null);
    loadTab(tab);
  }, [username, tab]);

  async function toggleFollow() {
    try {
      const path = "/users/" + username + "/follow";
      const result = profile.is_following ? await api.del(path) : await api.post(path);
      setProfile((current) => ({
        ...current,
        is_following: result.following,
        stats: {
          ...current.stats,
          followers: current.stats.followers + (result.following ? 1 : -1),
        },
      }));
    } catch (err) {
      setError(err.message);
    }
  }

  if (error && !profile) return <p className="error">{error}</p>;
  if (!profile) return <p className="status">Loading...</p>;
  const { favorites, stats } = profile;

  return (
    <>
      <section className="profile-header">
        <Avatar user={profile} size="lg" />
        <div className="profile-info">
          <h1>{profile.username}</h1>
          {profile.bio && <p>{profile.bio}</p>}
          {profile.is_me ? (
            <Link to="/settings" className="btn btn-small">Edit profile</Link>
          ) : (
            <button type="button" className={"btn btn-small" + (profile.is_following ? " btn-active" : "")} onClick={toggleFollow}>
              {profile.is_following ? "Following" : "Follow"}
            </button>
          )}
        </div>
        <div className="profile-stats">
          <div><strong>{stats.reviews}</strong><span>Albums rated</span></div>
          <div><strong>{stats.likes}</strong><span>Likes</span></div>
          <div><strong>{stats.shelf}</strong><span>Shelf</span></div>
          <button type="button" onClick={() => setTab("followers")}><strong>{stats.followers}</strong><span>Followers</span></button>
          <button type="button" onClick={() => setTab("following")}><strong>{stats.following}</strong><span>Following</span></button>
        </div>
      </section>

      {error && <p className="error">{error}</p>}

      <section className="section">
        <h2 className="section-title">Favorite albums</h2>
        <AlbumGrid albums={favorites.albums} empty="No favorite albums yet." />
      </section>

      <div className="profile-columns">
        <section className="section">
          <h2 className="section-title">Favorite artists</h2>
          {favorites.artists.length ? (
            <div className="artist-row">
              {favorites.artists.map((artist) => (
                <Link key={artist.id} to={"/artists/" + artist.id} className="artist-card">
                  <img src={artist.picture || "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' fill='%232c3440'/%3E%3C/svg%3E"} alt={artist.name} loading="lazy" />
                  <span>{artist.name}</span>
                </Link>
              ))}
            </div>
          ) : <p className="muted">No favorite artists yet.</p>}
        </section>
        <section className="section">
          <h2 className="section-title">Favorite genres</h2>
          {favorites.genres.length ? (
            <div className="chips">{favorites.genres.map((genre) => <span key={genre.id} className="chip">{genre.name}</span>)}</div>
          ) : <p className="muted">No favorite genres yet.</p>}
        </section>
      </div>

      <nav className="tabs">
        {TABS.map((item) => (
          <button key={item.key} type="button" className={tab === item.key ? "active" : ""} onClick={() => setTab(item.key)}>
            {item.label}
          </button>
        ))}
      </nav>

      {tabData?.tab !== tab ? <p className="status">Loading...</p> : tab === "reviews" ? (
        tabData.items.length ? tabData.items.map((review) => <ReviewCard key={review.id} review={review} showAlbum />) : <p className="muted">No reviews yet.</p>
      ) : ["followers", "following"].includes(tab) ? (
        tabData.items.length ? (
          <div className="user-list">
            {tabData.items.map((person) => (
              <Link key={person.id} to={"/users/" + person.username} className="user-list-item">
                <Avatar user={person} size="md" /><strong>{person.username}</strong>
              </Link>
            ))}
          </div>
        ) : <p className="muted">No users here yet.</p>
      ) : (
        <AlbumGrid albums={tabData.items} empty={tab === "likes" ? "No liked albums yet." : "The shelf is empty."} />
      )}
      {tabData?.tab === tab && (
        <LoadMore
          pagination={tabData.pagination}
          loading={loadingMore}
          onClick={() => {
            setLoadingMore(true);
            loadTab(tab, tabData.pagination.next_cursor, true);
          }}
        />
      )}
    </>
  );
}
