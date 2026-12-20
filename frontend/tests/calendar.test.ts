import test from 'node:test'
import assert from 'node:assert/strict'
import { daySlots, time, dateKey, fits } from '../src/calendar.ts'
import { demo } from '../src/demo.ts'
import type { Slot } from '../src/calendar.ts'

test('Berlin daylight saving transitions keep UTC instants unique', () => {
  for (const [date, count] of [
    ['2026-03-29', 46],
    ['2026-10-25', 50],
  ] as const) {
    const slots = daySlots(date)
    assert.equal(new Set(slots.map((s) => s.start)).size, count)
    assert.equal(time(slots.at(-1)!.start), '23:30')
  }
})
test('booking durations respect the next occupied half hour', () => {
  const slots = daySlots(dateKey())
  slots[1].busy.push(1)
  assert.ok(fits(slots, 1, slots[0].start, 30))
  assert.ok(!fits(slots, 1, slots[0].start, 60))
  assert.ok(fits(slots, 2, slots[0].start, 60))
})
test('demo reservations can be cancelled and never fall through to network', () => {
  const path = '/slots?day=' + dateKey(1)
  const slots = demo(path, 'GET', null) as Slot[]
  const start = slots.find((s) => !s.busy.includes(1))!.start
  const body = { court_id: 1, start, minutes: 30, partners: [], mode: 'solo' }
  const { id } = demo('/bookings', 'POST', body) as { id: number }
  assert.throws(() => demo('/bookings', 'POST', body))
  demo('/bookings/' + id, 'DELETE', null)
  assert.deepEqual(demo('/bookings', 'GET', null), [])
  assert.throws(() => demo('/admin/users', 'GET', null))
})
test('demo role switching is confined to the adapter', () => {
  demo('/demo/role', 'PATCH', {})
  assert.ok(Array.isArray(demo('/admin/users', 'GET', null)))
  demo('/demo/role', 'PATCH', {})
  assert.throws(() => demo('/admin/users', 'GET', null))
})
