import { useEffect, useState } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import Navbar from './components/Navbar.jsx'
import ProtectedRoute from './components/ProtectedRoute.jsx'
import AlbumPage from './pages/AlbumPage.jsx'
import ArtistPage from './pages/ArtistPage.jsx'
import EditProfile from './pages/EditProfile.jsx'
import Feed from './pages/Feed.jsx'
import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import Notifications from './pages/Notifications.jsx'
import Profile from './pages/Profile.jsx'
import Register from './pages/Register.jsx'
import Search from './pages/Search.jsx'

function Layout() {
  const [stale, setStale] = useState(false)
  useEffect(() => {
    const show = () => setStale(true)
    window.addEventListener('integration:stale', show)
    return () => window.removeEventListener('integration:stale', show)
  }, [])
  return (
    <>
      <Navbar />
      <main className="container">
        {stale && (
          <div className="integration-banner" role="status">
            Deezer is temporarily unavailable. Some information may be out of date.
            <button type="button" onClick={() => setStale(false)} aria-label="Dismiss">×</button>
          </div>
        )}
        <Outlet />
      </main>
    </>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Home />} />
        <Route path="/search" element={<Search />} />
        <Route path="/feed" element={<Feed />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/albums/:id" element={<AlbumPage />} />
        <Route path="/artists/:id" element={<ArtistPage />} />
        <Route path="/users/:username" element={<Profile />} />
        <Route path="/settings" element={<EditProfile />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
