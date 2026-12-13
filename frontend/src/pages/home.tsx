import { GlassCard } from '../components/liquid-glass/glass-card'
import { duration, size, type Client, type Day } from '../api'
import { Btn, Chart, Loading, Row, Title, useLoad } from '../ui'

type Overview = {
  check: any; clients: Client[]; history: Day[]
  system: { uptime: number; load: number[]; cpus: number; mem_used: number; mem_total: number; disk_used: number; disk_total: number; reboot: boolean }
}

function Tile({ value, label, color }: { value: string; label: string; color: string }) {
  return (
    <GlassCard className={`rounded-[22px] bg-gradient-to-br p-4 text-white ${color}`}>
      <div className="text-2xl font-bold">{value}</div><div className="text-[13px] opacity-85">{label}</div>
    </GlassCard>
  )
}

export function Home({ go }: { go: (tab: 'add' | 'routes' | 'clients') => void }) {
  const { data: o, error } = useLoad<Overview>('overview')
  if (!o) return <Loading error={error} />
  const up = o.check.service?.active && o.check.ok
  const s = o.system
  const month = o.clients.reduce((a, c) => a + c.month_rx + c.month_tx, 0)
  return (
    <>
      <div className="panel mb-3 flex items-center gap-3">
        <span className={`grid size-12 place-items-center rounded-2xl text-2xl text-white ${up ? 'bg-emerald-500' : 'bg-rose-500'}`}>{up ? '✓' : '!'}</span>
        <div><div className="text-xl font-bold">{up ? 'VPN работает' : 'VPN не работает'}</div><div className="hint">{o.check.endpoint}</div></div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Tile color="from-violet-600 to-indigo-500" value={`${o.clients.filter(c => c.online).length} / ${o.clients.length}`} label="в сети / всего" />
        <Tile color="from-sky-600 to-cyan-500" value={size(month)} label="трафик за месяц" />
        <Tile color="from-fuchsia-600 to-rose-500" value={duration(s.uptime)} label="без перезагрузки" />
        <Tile color="from-emerald-600 to-teal-500" value={s.load[0].toFixed(2)} label={`нагрузка, ядер: ${s.cpus}`} />
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <Btn color="green" onClick={() => go('add')}>➕ Клиент</Btn>
        <Btn color="orange" onClick={() => go('routes')}>🧭 Маршруты</Btn>
      </div>
      <Title>Статистика</Title>
      <Chart history={o.history} title="Трафик" value={d => d.rx + d.tx} gradient="from-violet-600 to-sky-400" />
      <Chart history={o.history} title="Время в сети" value={d => d.online} format={duration} gradient="from-emerald-600 to-lime-400" />
      <Title>Сервер</Title>
      <div className="panel">
        <Row label="Порт" value={`${o.check.port.number}/udp`} />
        <Row label="Протокол" value={`AmneziaWG ${o.check.protocol}`} />
        <Row label="Память" value={`${size(s.mem_used)} из ${size(s.mem_total)}`} />
        <Row label="Диск" value={`${size(s.disk_used)} из ${size(s.disk_total)}`} />
        {s.reboot && <Row label="⚠️ Нужна перезагрузка" value="после обновления" />}
      </div>
    </>
  )
}
