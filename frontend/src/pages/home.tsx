import { date, duration, size, type Client, type Day } from '../api'
import { Btn, Chart, Loading, Row, Title, useLoad } from '../ui'

type Overview = {
  title: string; note: string; blocks: string[]; ok: boolean; endpoint: string; port: number; protocol: string
  total: number; online: string[]; blocked: number; today: number; week: number; month: number; month_online: number
  top: [string, number][]; expiring: [string, number][]; clients: Client[]; history: Day[]
  bot?: { uptime: number; admins: number; backup_last: string | null; actions: number }
  system: { uptime: number; load: number[]; cpus: number; mem_used: number; mem_total: number; disk_used: number; disk_total: number; reboot: boolean }
}

const Stat = ({ value, label }: { value: string; label: string }) => (
  <div className="panel"><div className="text-xl font-semibold">{value}</div><div className="hint">{label}</div></div>
)
const Meter = ({ label, used, total, text }: { label: string; used: number; total: number; text: string }) => (
  <div className="line py-2.5">
    <div className="flex justify-between gap-3"><span>{label}</span><span className="hint">{text}</span></div>
    <div className="mt-2 h-1 overflow-hidden rounded-full bg-(--soft)">
      <div className="h-full bg-(--accent)" style={{ width: `${Math.min(100, (used / total) * 100)}%` }} />
    </div>
  </div>
)

export function Home({ go, open }: { go: (tab: 'add' | 'routes' | 'settings') => void; open: (name: string) => void }) {
  const { data: o, error } = useLoad<Overview>('overview')
  if (!o) return <Loading error={error} />
  const s = o.system
  const on = (block: string) => o.blocks.includes(block)
  const link = (name: string) => <button className="underline-offset-2 active:underline" onClick={() => open(name)}>{name}</button>
  return (
    <>
      <h1 className="px-1 text-2xl font-semibold break-words">{o.title}</h1>
      {o.note && <p className="hint px-1">{o.note}</p>}
      <p className="mt-1 mb-3 px-1 text-sm">
        <span className={`mr-2 inline-block size-2 rounded-full ${o.ok ? 'bg-(--accent)' : 'bg-(--danger)'}`} />
        {o.ok ? 'VPN работает' : 'VPN не работает'} <span className="hint">· без перезагрузки {duration(s.uptime)}</span>
      </p>
      <div className="grid grid-cols-2 gap-2">
        <Btn kind="main" onClick={() => go('add')}>Новый клиент</Btn>
        <Btn onClick={() => go('routes')}>Маршруты</Btn>
      </div>
      {on('clients') && <>
        <Title>Клиенты</Title>
        <div className="grid grid-cols-3 gap-2">
          <Stat value={String(o.total)} label="всего" />
          <Stat value={String(o.online.length)} label="в сети" />
          <Stat value={String(o.blocked)} label="отключено" />
        </div>
        {o.online.length > 0 && <div className="panel mt-2">{o.online.map(n => <Row key={n} label={link(n)} value="в сети" />)}</div>}
      </>}
      {on('traffic') && <>
        <Title>Трафик</Title>
        <div className="mb-2 grid grid-cols-3 gap-2">
          <Stat value={size(o.today)} label="сегодня" />
          <Stat value={size(o.week)} label="за 7 дней" />
          <Stat value={size(o.month)} label="за месяц" />
        </div>
        <Chart history={o.history} title="Трафик" value={d => d.rx + d.tx} />
        <Chart history={o.history} title="Время в сети" value={d => d.online} format={duration} />
      </>}
      {on('top') && o.top.length > 0 && <>
        <Title>Кто больше расходует за месяц</Title>
        <div className="panel">{o.top.map(([n, v]) => <Row key={n} label={link(n)} value={size(v)} />)}</div>
      </>}
      {on('expiring') && o.expiring.length > 0 && <>
        <Title>Ближайшие сроки</Title>
        <div className="panel">{o.expiring.map(([n, t]) => <Row key={n} label={link(n)} value={date(t)} />)}</div>
      </>}
      {on('server') && <>
        <Title>Сервер</Title>
        <div className="panel">
          <Row label="Адрес" value={o.endpoint} />
          <Row label="Порт" value={`${o.port}/udp`} />
          <Row label="Протокол" value={`AmneziaWG ${o.protocol}`} />
          <Meter label="Процессор" used={s.load[0]} total={s.cpus} text={`${s.load[0].toFixed(2)} из ${s.cpus}`} />
          <Meter label="Память" used={s.mem_used} total={s.mem_total} text={`${size(s.mem_used)} из ${size(s.mem_total)}`} />
          <Meter label="Диск" used={s.disk_used} total={s.disk_total} text={`${size(s.disk_used)} из ${size(s.disk_total)}`} />
          {s.reboot && <Row label="Нужна перезагрузка" value="после обновления" />}
        </div>
      </>}
      {on('bot') && o.bot && <>
        <Title>Бот</Title>
        <div className="panel">
          <Row label="Работает" value={duration(o.bot.uptime)} />
          <Row label="Админов" value={o.bot.admins} />
          <Row label="Действий за 7 дней" value={o.bot.actions} />
          <Row label="Последний бэкап" value={o.bot.backup_last || 'ещё не было'} />
        </div>
      </>}
      <button className="hint mt-4 block w-full underline" onClick={() => go('settings')}>Настроить этот экран</button>
    </>
  )
}
