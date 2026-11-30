// Routen (SPEC 6.1) mit HashRouter, Auth-Wächter und App-Rahmen.
import { lazy, Suspense, useEffect, type ReactNode } from 'react'
import { HashRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './app/AuthContext.tsx'
import { Shell } from './app/Shell.tsx'
import { SkeletonCard } from './components/EmptyState.tsx'
import Activities from './screens/Activities.tsx'
import ActivityDetail from './screens/ActivityDetail.tsx'
import Coaching from './screens/Coaching.tsx'
import Events from './screens/Events.tsx'
import Health from './screens/Health.tsx'
import Home from './screens/Home.tsx'
import Journal from './screens/Journal.tsx'
import Login from './screens/Login.tsx'
import More from './screens/More.tsx'
import Recovery from './screens/Recovery.tsx'
import Reports from './screens/Reports.tsx'
import Settings from './screens/Settings.tsx'
import Sleep from './screens/Sleep.tsx'
import Strain from './screens/Strain.tsx'
import Trends from './screens/Trends.tsx'

// Entwickler-Galerie der Diagramme: nur im Dev-Server (npm run dev), nicht im Produktions-Build.
const ChartGallery = import.meta.env.DEV ? lazy(() => import('./screens/dev/ChartGallery.tsx')) : null

/** Nicht angemeldet (und kein Demo) → Weiterleitung auf #/login. */
function RequireAuth({ children }: { children: ReactNode }) {
  const { session } = useAuth()
  if (session === undefined) {
    return (
      <div className="main" style={{ paddingTop: 64 }}>
        <SkeletonCard height={220} />
      </div>
    )
  }
  if (session === null) return <Navigate to="/login" replace />
  return <>{children}</>
}

/** Bei Routenwechsel nach oben scrollen (außer bei Sprungmarken wie #garmin-key). */
function ScrollToTop() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (!hash) window.scrollTo(0, 0)
  }, [pathname, hash])
  return null
}

export function AppRoutes() {
  return (
    <HashRouter>
      <ScrollToTop />
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<RequireAuth><Shell /></RequireAuth>}>
          <Route index element={<Home />} />
          <Route path="recovery/:date?" element={<Recovery />} />
          <Route path="strain/:date?" element={<Strain />} />
          <Route path="sleep/:date?" element={<Sleep />} />
          <Route path="trends" element={<Trends />} />
          <Route path="activities" element={<Activities />} />
          <Route path="activities/:id" element={<ActivityDetail />} />
          <Route path="coaching" element={<Coaching />} />
          <Route path="journal" element={<Journal />} />
          <Route path="health" element={<Health />} />
          <Route path="reports" element={<Reports />} />
          <Route path="events" element={<Events />} />
          <Route path="settings" element={<Settings />} />
          <Route path="more" element={<More />} />
          {ChartGallery ? <Route path="dev/charts" element={<Suspense fallback={null}><ChartGallery /></Suspense>} /> : null}
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </HashRouter>
  )
}
