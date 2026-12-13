import { useState } from 'react'
import { api, confirmBox, date } from '../api'
import { Btn, Loading, Row, Title, run, toast, useLoad } from '../ui'

type Settings = { role: string; admins: number[]; backup_hour: number; backup_last: string | null; journal: [number, number, string, string, string][] }

export function SettingsPage() {
  const { data: s, error, reload } = useLoad<Settings>('settings')
  const [password, setPassword] = useState('')
  const [admin, setAdmin] = useState('')
  if (!s) return <Loading error={error} />
  const post = async (what: string, data: object = {}) => { await api('settings/' + what, data) }
  return (
    <>
      <h1 className="mb-3 px-1 text-2xl font-bold">Настройки</h1>
      <div className="panel">
        <Btn color="orange" onClick={async () => {
          if (await confirmBox('Перезапустить VPN? Клиенты ненадолго отключатся.')) { await post('restart'); toast('Перезапущен') }
        }}>♻️ Перезапустить VPN</Btn>
      </div>
      {s.role === 'owner' && <>
        <Title>Бэкап моего сервера</Title>
        <div className="panel space-y-3">
          <Row label="Последний" value={s.backup_last || 'ещё не было'} />
          <label className="hint block">Приходит каждый день в этот час (время сервера)
            <select className="field mt-1" defaultValue={s.backup_hour} onChange={e => run(async () => { await post('backup_hour', { hour: Number(e.target.value) }); toast('Сохранено') })}>
              {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{h}:00</option>)}
            </select>
          </label>
          <input className="field" type="password" autoComplete="new-password" placeholder="Новый пароль бэкапа" value={password} onChange={e => setPassword(e.target.value)} />
          <Btn onClick={async () => { await post('backup_password', { password }); setPassword(''); toast('Пароль сохранён. Запомните его') }}>🔑 Сохранить пароль</Btn>
          <Btn color="green" onClick={async () => { await post('backup_now'); toast('Отправил в чат'); await reload() }}>💾 Прислать бэкап сейчас</Btn>
        </div>
        <Title>Поделиться ботом</Title>
        <div className="panel space-y-3">
          <p className="hint">Установщик без ваших ключей, клиентов и токена.</p>
          <Btn color="blue" onClick={async () => { await post('installer'); toast('Отправил в чат') }}>📦 Установщик для друга</Btn>
        </div>
        <Title>Админы</Title>
        <div className="panel space-y-3">
          {s.admins.map(id => <Row key={id} label={id} value={<button className="chip" onClick={() => run(async () => {
            if (await confirmBox(`Удалить админа ${id}?`)) { await post('admin_del', { id }); await reload() }
          })}>удалить ✕</button>} />)}
          <input className="field" inputMode="numeric" placeholder="Telegram ID нового админа" value={admin} onChange={e => setAdmin(e.target.value)} />
          <Btn color="green" onClick={async () => { await post('admin_add', { id: admin.trim() }); setAdmin(''); await reload() }}>Добавить админа</Btn>
        </div>
        <Title>Журнал</Title>
        <div className="panel">
          {s.journal.map((j, i) => <Row key={i} label={`${j[2]} ${j[3]}`} value={`${date(j[0])} · ${j[1]}`} />)}
          {!s.journal.length && <p className="hint">Пусто</p>}
        </div>
      </>}
    </>
  )
}
