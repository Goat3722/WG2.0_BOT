import { Loading, Title, toast, useLoad } from '../ui'

type Server = { name: string; note?: string; host?: string; url?: string; ip?: string; ip2?: string }
type Catalog = { dot: Server[]; doh: Server[]; plain: Server[] }

const Value = ({ label, value }: { label: string; value: string }) => (
  <button type="button" className="line flex w-full items-center justify-between gap-3 py-2 text-left"
    onClick={() => navigator.clipboard.writeText(value).then(() => toast('Скопировано: ' + value), () => toast('Не получилось скопировать'))}>
    <span className="hint shrink-0">{label}</span><span className="min-w-0 break-all text-right font-mono text-sm">{value}</span>
  </button>
)

const List = ({ servers }: { servers: Server[] }) => (
  <div className="space-y-2">
    {servers.map(s => (
      <div key={s.name} className="panel">
        <b>{s.name}</b>{s.note && <p className="hint">{s.note}</p>}
        {s.host && <Value label="Хост" value={s.host} />}
        {s.url && <Value label="Ссылка" value={s.url} />}
        {s.ip && <Value label="Основной" value={s.ip} />}
        {s.ip2 && <Value label="Запасной" value={s.ip2} />}
      </div>
    ))}
  </div>
)

export function Dns() {
  const { data, error } = useLoad<Catalog>('dns')
  if (!data) return <Loading error={error} />
  return (
    <>
      <p className="hint mb-3 px-1">Нажмите на значение, чтобы скопировать. Keenetic и Netcraze: «Интернет-фильтры» → «Настройка DNS».</p>
      <Title>DNS over TLS, порт 853</Title>
      <List servers={data.dot} />
      <Title>DNS over HTTPS</Title>
      <List servers={data.doh} />
      <Title>Без шифрования</Title>
      <p className="hint mb-2 px-1">Такие запросы провайдер может подменять, лучше DoT или DoH.</p>
      <List servers={data.plain} />
    </>
  )
}
