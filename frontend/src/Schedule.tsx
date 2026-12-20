import { useEffect, useState, useRef } from 'react'
import {
  Button,
  Drawer,
  Group,
  NativeSelect,
  Stack,
  Text,
  TextInput,
} from '@mantine/core'
import { api } from './api'
import { dateKey, local, time, counts, maximum, modes, fits } from './calendar'
import type { Court, Mode, Person, Slot, RequestBody } from './calendar'
import css from './ui.module.css'

function Player({
  index,
  select,
}: {
  index: number
  select: (id: number | null | undefined) => void
}) {
  const [query, set] = useState('')
  const [hits, show] = useState<Person[]>([])
  const [error, warn] = useState(false)
  useEffect(() => {
    let current = true
    if (query.trim().length < 2) return
    const timer = setTimeout(
      () =>
        api<Person[]>('/members?q=' + encodeURIComponent(query.trim()))
          .then((rows) => {
            if (current) show(rows)
          })
          .catch(() => {
            if (current) warn(true)
          }),
      240,
    )
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [query])
  return (
    <div>
      <TextInput
        label={'Mitspieler ' + (index + 1)}
        placeholder="Gast oder Mitglied suchen"
        value={query}
        onChange={(e) => {
          set(e.target.value)
          select(e.target.value ? undefined : null)
          show([])
          warn(false)
        }}
      />
      {error && <Text>Suche fehlgeschlagen</Text>}
      <Group mt="xs">
        <Button
          variant="light"
          onClick={() => {
            set('')
            show([])
            select(null)
          }}
        >
          Gast
        </Button>
        {hits.map((p) => (
          <Button
            variant="outline"
            key={p.id}
            onClick={() => {
              select(p.id)
              set(p.name)
              show([])
            }}
          >
            {p.name}
          </Button>
        ))}
      </Group>
    </div>
  )
}

export function Schedule({
  courts,
  admin,
  book,
}: {
  courts: Court[]
  admin: boolean
  book: (r: RequestBody) => Promise<void>
}) {
  const [day, change] = useState(dateKey())
  const [slots, load] = useState<Slot[]>([])
  const [error, warn] = useState('')
  const [choice, choose] = useState<{ court: Court; start: string }>()
  const [mode, setMode] = useState<Mode>('solo')
  const [minutes, duration] = useState(30)
  const [partners, update] = useState<(number | null | undefined)[]>([])
  const [sending, send] = useState(false)
  const [retry, refresh] = useState(0)
  useEffect(() => {
    let current = true
    load([])
    warn('')
    if (day)
      api<Slot[]>('/slots?day=' + day)
        .then((s) => {
          if (current) load(s)
        })
        .catch((e) => {
          if (current) warn(e.message)
        })
    return () => {
      current = false
    }
  }, [day, retry])
  const scroll = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = scroll.current
    if (!node || !slots.length) return
    node.scrollTop = 0
    if (day === dateKey()) {
      const row = node.querySelector('td button:enabled')?.closest('tr')
      if (row)
        node.scrollTop =
          row.getBoundingClientRect().top -
          node.getBoundingClientRect().top -
          50
    }
  }, [slots, day])
  const available = courts.filter((c) => c.active)
  const ids = partners.filter((id) => id != null)
  const valid =
    !partners.includes(undefined) && new Set(ids).size === ids.length
  return (
    <Stack>
      <TextInput
        type="date"
        aria-label="Spieltag"
        min={dateKey()}
        max={admin ? '2100-12-31' : dateKey(13)}
        value={day}
        onChange={(e) => change(e.target.value)}
      />
      <Group gap={6}>
        {[0, 1, 2, 3, 4].map((i) => (
          <Button
            key={i}
            size="compact-sm"
            variant={day === dateKey(i) ? 'filled' : 'light'}
            onClick={() => change(dateKey(i))}
          >
            {i === 0 ? 'Heute' : local().add(i, 'day').format('dd D.')}
          </Button>
        ))}
      </Group>
      {error && <Text c="red">{error}</Text>}
      {!available.length ? (
        <Text>Keine aktiven Plätze</Text>
      ) : (
        <div ref={scroll} className={css.scroll}>
          <table className={css.grid}>
            <thead>
              <tr>
                <th>Zeit</th>
                {available.map((c) => (
                  <th key={c.id}>{c.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {slots
                .filter(
                  (s) => time(s.start) >= '07:00' && time(s.start) < '22:00',
                )
                .map((s) => (
                  <tr key={s.start}>
                    <th>{time(s.start)}</th>
                    {available.map((c) => {
                      const past = Date.parse(s.start) <= Date.now(),
                        busy = s.busy.includes(c.id)
                      return (
                        <td key={c.id}>
                          <button
                            aria-label={c.name + ' ' + time(s.start)}
                            disabled={past || busy}
                            onClick={() => {
                              choose({ court: c, start: s.start })
                              setMode('solo')
                              duration(30)
                              update([])
                              warn('')
                            }}
                          >
                            {past ? '–' : busy ? 'Belegt' : 'Frei'}
                          </button>
                        </td>
                      )
                    })}
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
      <Drawer
        position="bottom"
        size="auto"
        opened={!!choice}
        onClose={() => choose(undefined)}
        title="Platz buchen"
      >
        {choice && (
          <Stack maw={480} mx="auto" pb="lg">
            <Text fw={700}>
              {choice.court.name} ·{' '}
              {local(choice.start).format('dd D. MMMM, HH:mm')} Uhr
            </Text>
            <NativeSelect
              label="Spielmodus"
              value={mode}
              data={Object.entries(modes).map(([value, label]) => ({
                value,
                label,
              }))}
              onChange={(e) => {
                const m = e.target.value as Mode
                setMode(m)
                duration(30)
                update(Array(counts[m]).fill(null))
              }}
            />
            <NativeSelect
              label="Dauer"
              value={minutes}
              onChange={(e) => duration(Number(e.target.value))}
              data={[30, 60, 90, 120]
                .filter(
                  (n) =>
                    n <= maximum[mode] &&
                    fits(slots, choice.court.id, choice.start, n),
                )
                .map((n) => ({ label: n + ' Minuten', value: String(n) }))}
            />
            {partners.map((_, i) => (
              <Player
                key={mode + i}
                index={i}
                select={(id) =>
                  update((old) => old.map((v, j) => (i === j ? id : v)))
                }
              />
            ))}
            {!valid && (
              <Text>
                Bitte unterschiedliche Mitglieder aus der Trefferliste oder Gast
                wählen.
              </Text>
            )}
            {error && <Text c="red">{error}</Text>}
            <Button
              loading={sending}
              disabled={
                !valid || !fits(slots, choice.court.id, choice.start, minutes)
              }
              onClick={async () => {
                send(true)
                try {
                  await book({
                    court_id: choice.court.id,
                    start: choice.start,
                    minutes,
                    mode,
                    partners: partners as (number | null)[],
                  })
                  choose(undefined)
                } catch (e) {
                  warn((e as Error).message)
                } finally {
                  send(false)
                }
              }}
            >
              Verbindlich buchen
            </Button>
            {error && (
              <Button
                variant="light"
                onClick={() => {
                  choose(undefined)
                  refresh(retry + 1)
                }}
              >
                Kalender aktualisieren
              </Button>
            )}
          </Stack>
        )}
      </Drawer>
    </Stack>
  )
}
