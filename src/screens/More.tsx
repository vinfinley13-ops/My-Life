import { Link } from 'react-router-dom'
import { MORE_ITEMS } from '../app/nav.ts'
import { Card } from '../components/Card.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'

/** "Mehr": Aktivitäten, Health & Stress, Berichte, Ereignisse, Einstellungen. */
export default function More() {
  return (
    <div className="more">
      <PageHeader title="Mehr" />
      <Card flush>
        <nav className="list" aria-label="Weitere Bereiche" style={{ padding: '0 var(--sp-4)' }}>
          {MORE_ITEMS.map((it) => (
            <Link key={it.to} to={it.to} className="list__row">
              <span className="list__icon"><Icon name={it.icon} /></span>
              <span className="list__text">
                <span className="list__title">{it.label}</span>
                <span className="list__sub" style={{ display: 'block' }}>{it.sub}</span>
              </span>
              <Icon name="chevron-right" className="list__chev" />
            </Link>
          ))}
        </nav>
      </Card>
      <p className="xs center">Puls {__APP_VERSION__}</p>
    </div>
  )
}
