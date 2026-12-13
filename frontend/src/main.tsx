import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { GlassTabs } from './components/liquid-glass/glass-tabs'
import { login, tg } from './api'
import { AddClient, ClientCard, ClientList } from './pages/clients'
import { Home } from './pages/home'
import { RoutesPage } from './pages/routes'
import { SettingsPage } from './pages/settings'
import { Loading, Toast } from './ui'
import './styles.css'

type Tab = 'home' | 'clients' | 'routes' | 'settings'
type View = { tab: Tab; client?: string; add?: boolean }
const label = (icon: string, text: string) => <span className="flex flex-col items-center leading-tight"><span className="text-lg">{icon}</span><span className="text-[11px]">{text}</span></span>

function App() {
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [view, setView] = useState<View>({ tab: 'home' })
  useEffect(() => {
    tg.ready()
    tg.expand()
    const theme = () => document.documentElement.setAttribute('data-theme', tg.colorScheme === 'dark' ? 'dark' : 'light')
    theme()
    tg.onEvent?.('themeChanged', theme)
    login().then(() => setReady(true), e => setError(tg.initData ? e.message + '. Закройте и откройте панель снова.' : 'Откройте эту страницу из Telegram.'))
  }, [])
  const inner = !!(view.client || view.add)
  useEffect(() => {
    window.scrollTo(0, 0)
    if (!inner) { tg.BackButton.hide(); return }
    const back = () => setView({ tab: view.tab })
    tg.BackButton.onClick(back)
    tg.BackButton.show()
    return () => tg.BackButton.offClick(back)
  }, [view])
  if (!ready) return <Loading error={error} />
  const openClient = (client: string) => setView({ tab: 'clients', client })
  return (
    <main className="mx-auto max-w-xl">
      {view.client ? <ClientCard key={view.client} name={view.client} renamed={openClient} removed={() => setView({ tab: 'clients' })} />
        : view.add ? <AddClient created={openClient} />
        : view.tab === 'home' ? <Home go={t => setView(t === 'add' ? { tab: 'clients', add: true } : { tab: t })} />
        : view.tab === 'clients' ? <ClientList open={openClient} add={() => setView({ tab: 'clients', add: true })} />
        : view.tab === 'routes' ? <RoutesPage />
        : <SettingsPage />}
      <nav className="fixed inset-x-0 bottom-0 z-40 flex justify-center px-3" style={{ paddingBottom: 'calc(10px + var(--tg-safe-area-inset-bottom, 0px))' }}>
        <div className="panel !rounded-full !p-1.5">
          <GlassTabs aria-label="Разделы" size="lg" value={inner ? null : view.tab} onValueChange={(tab: Tab) => setView({ tab })}
            options={[{ value: 'home', label: label('📊', 'Обзор') }, { value: 'clients', label: label('👥', 'Клиенты') },
              { value: 'routes', label: label('🧭', 'Маршруты') }, { value: 'settings', label: label('⚙️', 'Ещё') }]} />
        </div>
      </nav>
      <Toast />
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
