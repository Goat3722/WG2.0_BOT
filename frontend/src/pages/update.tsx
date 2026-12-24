import { useEffect, useState } from 'react'
import { api, confirmBox } from '../api'
import { Btn, Row, Title, toast, useLoad } from '../ui'

type Info = {
  current: string; latest?: string; notes?: string; available?: boolean
  status: { state: 'running' | 'done' | 'failed' | 'latest'; text: string } | null
}

const sleep = (ms: number) => new Promise(done => setTimeout(done, ms))

export function Update() {
  const { data } = useLoad<Info>('update')
  const [found, setFound] = useState<Info | null>(null)
  const [progress, setProgress] = useState('')
  // Пока бот перезапускается, запросы падают: это нормально, ждём дальше
  const follow = async (from: string) => {
    for (let i = 0; i < 200; i++) {
      await sleep(3000)
      const now = await api<Info>('update').catch(() => null)
      if (!now) continue
      if (now.status?.state === 'failed') { setProgress(now.status.text); return }
      if (now.status?.state === 'latest') { setProgress(''); toast(now.status.text); return }
      if (now.status?.state === 'done' && now.current !== from) {
        toast('Обновлено до ' + now.current)
        await sleep(1500)
        location.reload()
        return
      }
      if (now.status) setProgress(now.status.text + '…')
    }
    setProgress('Обновление затянулось. Закройте панель и загляните позже.')
  }

  // Панель открыли, пока обновление уже идёт (например, запустили из бота)
  useEffect(() => {
    if (data?.status?.state === 'running') { setProgress(data.status.text + '…'); void follow(data.current) }
  }, [data])
  if (!data) return null

  const start = async () => {
    if (!await confirmBox('Обновить бота? Он перезапустится, это 1–3 минуты. VPN и клиенты продолжат работать.')) return
    await api('settings/update', {})
    setProgress('Начинаю…')
    void follow(data.current)
  }

  const busy = progress.endsWith('…')
  return (
    <>
      <Title>Обновление</Title>
      <div className="panel space-y-3">
        <Row label="Версия бота" value={data.current} />
        {found?.available && <>
          <p>Доступна версия <b>{found.latest}</b></p>
          <p className="hint max-h-48 overflow-y-auto break-words whitespace-pre-wrap">{found.notes?.replace(/\*\*|`/g, '')}</p>
          {!busy && <Btn kind="main" onClick={start}>Обновить до {found.latest}</Btn>}
        </>}
        {found && !found.available && !progress && <p className="hint">У вас последняя версия.</p>}
        {progress && <p className="hint" role="status">{progress}</p>}
        {!busy && <Btn onClick={async () => { setProgress(''); setFound(await api<Info>('update?check=1')) }}>Проверить обновления</Btn>}
      </div>
    </>
  )
}
