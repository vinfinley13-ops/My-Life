// App-Rahmen: Demo-Hinweis, Seitenleiste (≥ 1024 px), Tab-Leiste (< 1024 px) und Banner-Stapel oberhalb des Inhalts.
import { Link, Outlet, useLocation } from 'react-router-dom'
import { Banner } from '../components/Banner.tsx'
import { Icon, Logo } from '../components/Icon.tsx'
import { useData } from '../data/DataContext.tsx'
import { leaveDemo } from '../data/mode.ts'
import { useAuth } from './AuthContext.tsx'
import { isActive, SIDEBAR, TABS } from './nav.ts'
import { useBanners } from './StatusContext.tsx'

function BannerStack() {
  const items = useBanners()
  if (!items.length) return null
  return (
    <div className="banner-stack">
      {items.map((b) => (
        <Banner key={b.id} tone={b.tone} title={b.title} action={b.action}>{b.text}</Banner>
      ))}
    </div>
  )
}

export function Shell() {
  const { pathname } = useLocation()
  const { isDemo } = useData()
  const { session } = useAuth()
  return (
    <div className={`shell${isDemo ? ' shell--demo' : ''}`}>
      <aside className="sidebar" aria-label="Hauptnavigation">
        <div className="sidebar__brand">
          <Logo size={32} />
          <span className="sidebar__name">Puls</span>
        </div>
        <nav className="sidebar__nav">
          {SIDEBAR.map((n) => (
            <Link key={n.to} to={n.to} className={`navlink${isActive(n, pathname) ? ' is-active' : ''}`} aria-current={isActive(n, pathname) ? 'page' : undefined}>
              <Icon name={n.icon} />
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="sidebar__foot">{session?.email ?? ''}</div>
      </aside>

      <div className="shell__body">
        {isDemo ? (
          <div className="demo-bar">
            <Banner tone="demo" action={{ label: 'Beenden', onClick: leaveDemo }}>
              Demo-Modus – Beispieldaten, keine echten Werte
            </Banner>
          </div>
        ) : null}
        <main className="main" id="main">
          <BannerStack />
          <Outlet />
        </main>
      </div>

      <nav className="tabbar" aria-label="Hauptnavigation">
        {TABS.map((n) => {
          const on = isActive(n, pathname)
          return (
            <Link key={n.to} to={n.to} className={`tab${on ? ' is-active' : ''}`} aria-current={on ? 'page' : undefined}>
              <Icon name={n.icon} className="tab__icon" />
              <span>{n.label}</span>
            </Link>
          )
        })}
      </nav>
    </div>
  )
}
