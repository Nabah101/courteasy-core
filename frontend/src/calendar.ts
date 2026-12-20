import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc.js'
import timezone from 'dayjs/plugin/timezone.js'
import 'dayjs/locale/de.js'

dayjs.extend(utc)
dayjs.extend(timezone)
export const zone = 'Europe/Berlin'
export const local = (iso?: string) => dayjs.utc(iso).tz(zone).locale('de')
export const dateKey = (offset = 0) =>
  local().add(offset, 'day').format('YYYY-MM-DD')
export const time = (iso: string) => local(iso).format('HH:mm')
export const modes = { solo: 'Solo', einzel: 'Einzel', doppel: 'Doppel' }
export type Mode = keyof typeof modes
export const counts = { solo: 0, einzel: 1, doppel: 3 }
export const maximum = { solo: 60, einzel: 90, doppel: 120 }
export type Court = { id: number; name: string; active: boolean }
export type Person = { id: number; name: string }
export type Account = Person & {
  email: string
  is_admin: boolean
  is_active: boolean
}
export type Slot = { start: string; busy: number[] }
export type Booking = {
  id: number
  start: string
  end: string
  mode: Mode
  court: string
  players: string[]
}
export type RequestBody = {
  court_id: number
  start: string
  minutes: number
  mode: Mode
  partners: (number | null)[]
}
export function fits(
  slots: Slot[],
  id: number,
  start: string,
  minutes: number,
) {
  const index = slots.findIndex((s) => s.start === start)
  return (
    index >= 0 &&
    index + minutes / 30 <= slots.length &&
    slots.slice(index, index + minutes / 30).every((s) => !s.busy.includes(id))
  )
}
export function daySlots(day: string): Slot[] {
  const first = dayjs.tz(day, zone)
  const next = dayjs.tz(first.add(1, 'day').format('YYYY-MM-DD'), zone)
  return Array.from({ length: next.diff(first, 'minute') / 30 }, (_, i) => ({
    start: first.add(i * 30, 'minute').toISOString(),
    busy: [],
  }))
}
