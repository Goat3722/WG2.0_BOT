export type Client = {
  name: string; ip: string; expires_at: number | null; online: boolean; last_seen: number
  month_rx: number; month_tx: number; month_online: number; total_rx: number; total_tx: number; total_online: number
  limit_bytes: number; blocked: '' | 'manual' | 'limit'
}
export type Day = { day: string; rx: number; tx: number; online: number }
export type Term = { term?: string; until?: string }

export const tg = (window as any).Telegram.WebApp
let token = ''

export async function api<T = any>(path: string, data?: unknown): Promise<T> {
  const res = await fetch('/api/' + path, {
    method: data === undefined ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  const json = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(json.error || 'Ошибка ' + res.status)
  return json
}

export async function login() {
  const session = await api<{ token: string }>('auth', { initData: tg.initData })
  token = session.token
}

export const confirmBox = (text: string) => new Promise<boolean>(done => tg.showConfirm(text, done))

export function size(n: number) {
  const units = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ']
  let i = 0
  while (n >= 1024 && i < 4) { n /= 1024; i++ }
  return (i ? n.toFixed(1) : n) + ' ' + units[i]
}
export function duration(s: number) {
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60)
  return d ? `${d} д ${h} ч` : h ? `${h} ч ${m} мин` : `${m} мин`
}
export const ago = (ts: number) => (ts ? duration(Math.max(0, Date.now() / 1000 - ts)) + ' назад' : 'не было')
export const date = (ts: number | null) =>
  ts ? new Date(ts * 1000).toLocaleString('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }) : 'навсегда'
