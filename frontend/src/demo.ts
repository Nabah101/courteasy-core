import { dateKey, daySlots, fits, local, time } from './calendar.ts'
import type { Booking, RequestBody } from './calendar.ts'

const courts = [1, 2, 3].map((id) => ({
  id,
  name: 'Platz ' + id,
  active: true,
}))
const members = [
  { id: 2, name: 'Mitglied 02' },
  { id: 3, name: 'Mitglied 03' },
]
const accounts = members.map((m) => ({
  ...m,
  email: 'player' + m.id + '@example.org',
  is_admin: false,
  is_active: true,
}))
const me = {
  id: 1,
  name: 'Mitglied 01',
  email: 'demo@example.org',
  is_active: true,
  is_admin: false,
}
const bookings: Booking[] = []
let sequence = 0
function schedule(day: string) {
  return daySlots(day).map((slot, i) => {
    const start = Date.parse(slot.start)
    const busy = courts
      .filter((c) =>
        bookings.some(
          (b) =>
            b.court === c.name &&
            Date.parse(b.start) <= start &&
            Date.parse(b.end) > start,
        ),
      )
      .map((c) => c.id)
    const hour = Number(time(slot.start).slice(0, 2))
    if ((hour + Number(day.slice(-2))) % 3 !== 0)
      busy.push(1 + (Math.floor(i / 2) % 3))
    return { ...slot, busy }
  })
}
export function demo(path: string, method: string, body: unknown) {
  const [route, query] = path.split('?')
  const params = new URLSearchParams(query)
  if (route === '/demo/role' && method === 'PATCH') {
    me.is_admin = !me.is_admin
    return { ...me }
  }
  if (me.is_admin) {
    if (route === '/admin/users' && method === 'GET') return [...accounts]
    if (route.startsWith('/admin/users/') && method === 'PATCH') {
      const account = accounts.find(
        (a) => route === '/admin/users/' + a.id + '/active',
      )
      if (account) {
        account.is_active = (body as { active: boolean }).active
        return account
      }
    }
    if (route.startsWith('/courts') && method !== 'GET') {
      const { name, active } = body as { name: string; active: boolean }
      if (courts.some((c) => c.name === name && route !== '/courts/' + c.id))
        throw Error('Dieser Platzname ist bereits vergeben.')
      if (method === 'POST')
        return courts.push({ id: courts.length + 1, name, active: true })
      const court = courts.find((c) => route === '/courts/' + c.id)
      if (court) {
        if (!active && bookings.some((b) => b.court === court.name))
          throw Error('Dieser Platz hat noch Buchungen.')
        bookings.forEach((b) => {
          if (b.court === court.name) b.court = name
        })
        Object.assign(court, { name, active })
        return court
      }
    }
  }
  if (method === 'GET') {
    if (route === '/users/me') return me
    if (route === '/members')
      return accounts.filter(
        (m) =>
          m.is_active &&
          m.name.toLowerCase().includes((params.get('q') ?? '').toLowerCase()),
      )
    if (route === '/courts') return courts
    if (route === '/slots') return schedule(params.get('day') ?? dateKey())
    if (route === '/bookings')
      return [...bookings].sort((a, b) => a.start.localeCompare(b.start))
  }
  if (method === 'POST' && route === '/bookings') {
    const r = body as RequestBody
    const day = local(r.start).format('YYYY-MM-DD')
    const end = new Date(Date.parse(r.start) + r.minutes * 60000).toISOString()
    if (
      !fits(schedule(day), r.court_id, r.start, r.minutes) ||
      bookings.some((b) => b.start < end && b.end > r.start)
    )
      throw Error('Diese Zeit ist bereits belegt.')
    if (
      !me.is_admin &&
      bookings.reduce(
        (n, b) => n + (Date.parse(b.end) - Date.parse(b.start)) / 60000,
        r.minutes,
      ) > 120
    )
      throw Error('Das Kontingent von 120 Minuten ist überschritten.')
    const id = ++sequence
    bookings.push({
      id,
      start: r.start,
      end,
      court: courts.find((c) => c.id === r.court_id)!.name,
      mode: r.mode,
      players: [
        me.name,
        ...r.partners.map(
          (p) => members.find((m) => m.id === p)?.name ?? 'Gast',
        ),
      ],
    })
    return { id }
  }
  if (method === 'DELETE' && route.startsWith('/bookings/')) {
    const index = bookings.findIndex((b) => route === '/bookings/' + b.id)
    if (index >= 0) {
      bookings.splice(index, 1)
      return
    }
  }
  throw Error('In der Demo nicht verfügbar.')
}
