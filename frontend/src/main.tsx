import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  MantineProvider,
  Button,
  Stack,
  Group,
  Text,
  Title,
  Paper,
  TextInput,
  PasswordInput,
  Alert,
  Modal,
} from '@mantine/core'
import '@mantine/core/styles.css'
import css from './ui.module.css'
import { isDemo, api } from './api'
import { local, modes, time } from './calendar'
import type { Account, Court, Booking } from './calendar'
import { Schedule } from './Schedule'

function App() {
  const [user, setUser] = useState<Account | null>()
  const [page, go] = useState('Start')
  const [register, toggle] = useState(false)
  const [error, warn] = useState('')
  const [notice, notify] = useState('')
  const [courts, setCourts] = useState<Court[]>([])
  const [accounts, list] = useState<Account[]>([])
  const [games, setGames] = useState<Booking[]>([])
  const [cancel, ask] = useState<Booking>()
  const [version, refresh] = useState(0)
  const admin = page === 'Verwaltung' && user?.is_admin
  function navigate(next: string) {
    if (next !== page) setGames([])
    go(next)
    warn('')
    notify('')
  }
  async function action(fn: () => Promise<void>) {
    warn('')
    notify('')
    try {
      await fn()
      refresh((n) => n + 1)
    } catch (e) {
      warn((e as Error).message)
    }
  }
  useEffect(() => {
    function reset() {
      setUser(null)
      setGames([])
      setCourts([])
      list([])
      ask(undefined)
      navigate('Start')
    }
    window.addEventListener('signed-out', reset)
    api<Account>('/users/me')
      .then(setUser)
      .catch((e) => {
        setUser(null)
        if (e.message !== 'Bitte erneut anmelden.') warn(e.message)
      })
    return () => window.removeEventListener('signed-out', reset)
  }, [])
  useEffect(() => {
    if (!user) return
    let current = true
    Promise.all([
      api<Court[]>('/courts'),
      api<Booking[]>(admin ? '/bookings?all_members=true' : '/bookings'),
      admin ? api<Account[]>('/admin/users') : [],
    ])
      .then(([c, b, a]) => {
        if (current) {
          setCourts(c)
          setGames(b)
          list(a)
        }
      })
      .catch((e) => {
        if (current) warn(e.message)
      })
    return () => {
      current = false
    }
  }, [user, version, page, admin])
  const bookingList = (page === 'Start' ? games.slice(0, 1) : games).map(
    (b) => (
      <Paper withBorder p="md" key={b.id}>
        <Text size="sm" c="dimmed">
          {local(b.start).format('dddd, D. MMMM')}
        </Text>
        <Group justify="space-between">
          <Title order={3}>
            {time(b.start)} – {time(b.end)}
          </Title>
          <Text>{b.court}</Text>
        </Group>
        <Text>
          {modes[b.mode]} · {b.players.join(', ')}
        </Text>
        {Date.parse(b.start) > Date.now() && (
          <Button mt="sm" color="red" variant="subtle" onClick={() => ask(b)}>
            Stornieren
          </Button>
        )}
      </Paper>
    ),
  )
  return (
    <main className={css.shell}>
      <Stack gap="md">
        <Group justify="space-between">
          <Text fw={850} size="lg">
            Courteasy Core
          </Text>
          {isDemo && (
            <Text size="xs" fw={700} c="teal">
              DEMO · LOKAL
            </Text>
          )}
        </Group>
        {isDemo && user && (
          <Group justify="space-between">
            <Text size="sm">{user.is_admin ? 'Admin' : 'Mitglied'}</Text>
            <Button
              size="compact-sm"
              variant="light"
              onClick={() =>
                action(async () => {
                  setUser(await api<Account>('/demo/role', 'PATCH', {}))
                  navigate('Start')
                  setGames([])
                })
              }
            >
              Als {user.is_admin ? 'Mitglied' : 'Admin'} ansehen
            </Button>
          </Group>
        )}
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        {notice && <Alert>{notice}</Alert>}
        {user === undefined ? (
          <Text>Laden …</Text>
        ) : !user ? (
          <Paper p="xl" withBorder>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                const body = Object.fromEntries(new FormData(e.currentTarget))
                action(async () => {
                  if (register) {
                    await api('/auth/register', 'POST', body)
                    toggle(false)
                    notify('Neue Konten benötigen eine Freigabe.')
                  } else
                    setUser(await api<Account>('/auth/login', 'POST', body))
                })
              }}
            >
              <Stack>
                <Title>{register ? 'Registrieren' : 'Anmelden'}</Title>
                {register && (
                  <TextInput
                    label="Name"
                    name="name"
                    required
                    maxLength={100}
                  />
                )}
                <TextInput name="email" label="E-Mail" type="email" required />
                <PasswordInput
                  name="password"
                  label="Passwort"
                  required
                  minLength={8}
                  maxLength={128}
                />
                <Button type="submit">
                  {register ? 'Konto erstellen' : 'Anmelden'}
                </Button>
                <Button
                  variant="subtle"
                  onClick={() => {
                    toggle(!register)
                    warn('')
                  }}
                >
                  {register ? 'Zur Anmeldung' : 'Registrieren'}
                </Button>
              </Stack>
            </form>
          </Paper>
        ) : (
          <>
            {page === 'Start' ? (
              <>
                <section className={css.hero}>
                  <Text size="sm">{local().format('dddd, D. MMMM')}</Text>
                  <Title>Hallo, {user.name}!</Title>
                  <Text mt="xs">Wann spielst du das nächste Mal?</Text>
                  <Button
                    color="lime.3"
                    c="dark"
                    mt="lg"
                    onClick={() => navigate('Plätze')}
                  >
                    Platz buchen →
                  </Button>
                </section>
                {isDemo && (
                  <Text size="sm" c="dimmed">
                    Probiere Buchungen aus. Beim Neuladen wird die Demo
                    zurückgesetzt.
                  </Text>
                )}
                <Title order={3}>Nächste Buchung</Title>
              </>
            ) : (
              <Title order={2}>{page}</Title>
            )}
            {page === 'Plätze' && (
              <Schedule
                admin={user.is_admin}
                courts={courts}
                book={async (body) => {
                  await api('/bookings', 'POST', body)
                  navigate('Buchungen')
                  notify('Dein Platz ist gebucht.')
                }}
              />
            )}
            {page === 'Profil' && (
              <>
                <Text>
                  {user.name} · {user.email}
                </Text>
                {user.is_admin && (
                  <Button onClick={() => navigate('Verwaltung')}>
                    Verwaltung
                  </Button>
                )}
                {!isDemo && (
                  <>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        const body = Object.fromEntries(
                          new FormData(e.currentTarget),
                        )
                        action(async () => {
                          setUser(
                            await api<Account>('/users/me', 'PATCH', body),
                          )
                          notify('Profil gespeichert.')
                        })
                      }}
                    >
                      <TextInput
                        name="name"
                        label="Anzeigename"
                        defaultValue={user.name}
                        required
                        maxLength={100}
                      />
                      <Button mt="sm" type="submit">
                        Speichern
                      </Button>
                    </form>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        const body = Object.fromEntries(
                          new FormData(e.currentTarget),
                        )
                        action(async () => {
                          await api('/users/me/password', 'POST', body)
                          window.dispatchEvent(new Event('signed-out'))
                          notify('Passwort geändert. Bitte neu anmelden.')
                        })
                      }}
                    >
                      <PasswordInput
                        label="Bisheriges Passwort"
                        name="current_password"
                        required
                      />
                      <PasswordInput
                        label="Neues Passwort"
                        name="new_password"
                        required
                        minLength={8}
                        maxLength={128}
                      />
                      <Button mt="sm" type="submit">
                        Passwort ändern
                      </Button>
                    </form>
                    <Button
                      variant="outline"
                      onClick={() =>
                        action(async () => {
                          await api('/auth/session', 'DELETE')
                          window.dispatchEvent(new Event('signed-out'))
                        })
                      }
                    >
                      Abmelden
                    </Button>
                  </>
                )}
              </>
            )}
            {admin && (
              <>
                <Title order={3}>Mitglieder</Title>
                {accounts.map((a) => (
                  <Group key={a.id} justify="space-between">
                    <div>
                      <Text>{a.name}</Text>
                      <Text size="sm">{a.email}</Text>
                    </div>
                    {!a.is_admin && (
                      <Button
                        variant="light"
                        onClick={() =>
                          action(async () => {
                            await api(
                              '/admin/users/' + a.id + '/active',
                              'PATCH',
                              { active: !a.is_active },
                            )
                          })
                        }
                      >
                        {a.is_active ? 'Sperren' : 'Freigeben'}
                      </Button>
                    )}
                  </Group>
                ))}
                <Title order={3}>Plätze</Title>
                {[...courts, { id: 0, name: '', active: true }].map((c) => (
                  <form
                    key={c.id}
                    onSubmit={(e) => {
                      e.preventDefault()
                      const form = e.currentTarget
                      const data = new FormData(form)
                      const name = data.get('name')
                      action(async () => {
                        if (c.id)
                          await api('/courts/' + c.id, 'PATCH', {
                            name,
                            active: data.has('active'),
                          })
                        else {
                          await api('/courts', 'POST', { name })
                          form.reset()
                        }
                      })
                    }}
                  >
                    <Group>
                      <TextInput
                        aria-label="Platzname"
                        name="name"
                        defaultValue={c.name}
                        placeholder="Neuer Platz"
                        required
                        maxLength={80}
                      />
                      {!!c.id && (
                        <label>
                          <input
                            name="active"
                            type="checkbox"
                            defaultChecked={c.active}
                          />{' '}
                          Aktiv
                        </label>
                      )}
                      <Button type="submit" variant="light">
                        {c.id ? 'Speichern' : 'Anlegen'}
                      </Button>
                    </Group>
                  </form>
                ))}
                <Title order={3}>Alle Buchungen</Title>
              </>
            )}
            {(admin || page === 'Start' || page === 'Buchungen') &&
              (games.length ? (
                bookingList
              ) : (
                <Paper p="lg" withBorder>
                  Keine anstehenden Buchungen.
                </Paper>
              ))}
            <Modal
              opened={!!cancel}
              onClose={() => ask(undefined)}
              title="Buchung stornieren?"
            >
              <Text>
                {cancel?.court} ·{' '}
                {cancel && local(cancel.start).format('DD.MM. HH:mm')}
              </Text>
              <Group mt="md">
                <Button variant="light" onClick={() => ask(undefined)}>
                  Zurück
                </Button>
                <Button
                  color="red"
                  onClick={() =>
                    action(async () => {
                      ask(undefined)
                      await api('/bookings/' + cancel!.id, 'DELETE')
                      notify('Buchung storniert.')
                    })
                  }
                >
                  Ja, stornieren
                </Button>
              </Group>
            </Modal>
            <nav className={css.nav}>
              {['Start', 'Plätze', 'Buchungen', 'Profil'].map((item) => (
                <button
                  key={item}
                  aria-current={page === item ? 'page' : undefined}
                  onClick={() => {
                    setGames([])
                    navigate(item)
                    refresh((v) => v + 1)
                  }}
                >
                  {item}
                </button>
              ))}
            </nav>
          </>
        )}
      </Stack>
    </main>
  )
}
createRoot(document.getElementById('root')!).render(
  <MantineProvider theme={{ primaryColor: 'teal', defaultRadius: 'md' }}>
    <App />
  </MantineProvider>,
)
