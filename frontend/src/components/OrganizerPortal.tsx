import { useEffect, useState, type FormEvent } from 'react'
import axios from 'axios'
import EventModerationWorkspace from './EventModerationWorkspace'
import {
  AlertCircle,
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  LogIn,
  LogOut,
  ShieldCheck,
  Ticket,
  UserRound,
} from 'lucide-react'

type OrganizerPortalProps = {
  apiBaseUrl: string
  onBack: () => void
}

type TokenResponse = {
  access_token: string
  token_type: string
  expires_in: number
}

type UserProfile = {
  id: string
  email: string
  role: string
  created_at: string
}

type CreatedEvent = {
  id: string
  title: string
  city: string
  venue: string
  starts_at: string
  description: string
}

type AuthMode = 'register' | 'login'
type AuthStatus = 'checking' | 'signed_out' | 'authorized' | 'forbidden'

const TOKEN_KEY = 'spotly_access_token'

function getApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') {
      return detail
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => item.msg ?? 'Invalid input')
        .join(', ')
    }

    if (error.code === 'ECONNABORTED') {
      return 'The server took too long to respond. Please try again.'
    }

    if (!error.response) {
      return 'Unable to connect to Spotly. Check that the backend is running.'
    }

    return `Request failed (${error.response.status}). Please try again.`
  }

  return 'Something went wrong. Please try again.'
}

export default function OrganizerPortal({
  apiBaseUrl,
  onBack,
}: OrganizerPortalProps) {
  const [token, setToken] = useState(
    () => localStorage.getItem(TOKEN_KEY) ?? '',
  )

  const [authStatus, setAuthStatus] = useState<AuthStatus>(
    () => (localStorage.getItem(TOKEN_KEY) ? 'checking' : 'signed_out'),
  )

  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [authMode, setAuthMode] = useState<AuthMode>('register')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [authLoading, setAuthLoading] = useState(false)
  const [authError, setAuthError] = useState('')

  const [title, setTitle] = useState('')
  const [city, setCity] = useState('')
  const [venue, setVenue] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [description, setDescription] = useState('')
  const [tierName, setTierName] = useState('General')
  const [priceRupees, setPriceRupees] = useState('499')
  const [capacity, setCapacity] = useState('100')
  const [creatingEvent, setCreatingEvent] = useState(false)
  const [createdEvent, setCreatedEvent] = useState<CreatedEvent | null>(null)
  const [eventError, setEventError] = useState('')

  useEffect(() => {
    if (!token) {
      return
    }

    let cancelled = false

    const verifySession = async () => {
      try {
        const response = await axios.get<UserProfile>(
          `${apiBaseUrl}/auth/me`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
            timeout: 10000,
          },
        )

        if (cancelled) return

        setProfile(response.data)

        if (
          response.data.role === 'organizer' ||
          response.data.role === 'admin'
        ) {
          setAuthStatus('authorized')
        } else {
          setAuthStatus('forbidden')
        }
      } catch (error) {
        if (cancelled) return

        if (
          axios.isAxiosError(error) &&
          error.response?.status === 401
        ) {
          localStorage.removeItem(TOKEN_KEY)
          setToken('')
          setProfile(null)
          setAuthStatus('signed_out')
          setAuthError('Your session expired. Please sign in again.')
        } else {
          setAuthStatus('signed_out')
          setAuthError(getApiError(error))
        }
      }
    }

    void verifySession()

    return () => {
      cancelled = true
    }
  }, [apiBaseUrl, token])

  const handleAuthentication = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setAuthError('')
    setAuthLoading(true)

    try {
      if (authMode === 'register') {
        await axios.post(
          `${apiBaseUrl}/auth/register`,
          {
            email: email.trim(),
            password,
            role: 'organizer',
          },
          { timeout: 15000 },
        )
      }

      const response = await axios.post<TokenResponse>(
        `${apiBaseUrl}/auth/login`,
        {
          email: email.trim(),
          password,
        },
        { timeout: 15000 },
      )

      localStorage.setItem(TOKEN_KEY, response.data.access_token)
      setProfile(null)
      setAuthStatus('checking')
      setPassword('')
      setToken(response.data.access_token)
    } catch (error) {
      setAuthError(getApiError(error))
    } finally {
      setAuthLoading(false)
    }
  }

  const handleSignOut = () => {
    localStorage.removeItem(TOKEN_KEY)
    setToken('')
    setProfile(null)
    setAuthStatus('signed_out')
    setCreatedEvent(null)
    setEventError('')
    setAuthError('')
    setPassword('')
  }

  const handleCreateEvent = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setEventError('')
    setCreatedEvent(null)

    const price = Number(priceRupees)
    const ticketCapacity = Number(capacity)

    if (
      !Number.isFinite(price) ||
      price < 0 ||
      !Number.isInteger(price * 100) ||
      price * 100 > 2147483647
    ) {
      setEventError('Enter a valid ticket price with up to two decimal places.')
      return
    }

    if (
      !Number.isInteger(ticketCapacity) ||
      ticketCapacity < 1 ||
      ticketCapacity > 2147483647
    ) {
      setEventError('Ticket capacity must be a positive whole number.')
      return
    }

    const localDate = new Date(startsAt)

    if (!startsAt || Number.isNaN(localDate.getTime())) {
      setEventError('Choose a valid event date and time.')
      return
    }

    if (localDate.getTime() <= Date.now()) {
      setEventError('The event date and time must be in the future.')
      return
    }

    setCreatingEvent(true)

    try {
      const response = await axios.post<CreatedEvent>(
        `${apiBaseUrl}/events`,
        {
          title: title.trim(),
          city: city.trim(),
          venue: venue.trim(),
          starts_at: localDate.toISOString(),
          description: description.trim(),
          ticket_tier: {
            name: tierName.trim(),
            price_paise: Math.round(price * 100),
            capacity: ticketCapacity,
          },
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 15000,
        },
      )

      setCreatedEvent(response.data)
      setTitle('')
      setCity('')
      setVenue('')
      setStartsAt('')
      setDescription('')
      setTierName('General')
      setPriceRupees('499')
      setCapacity('100')
    } catch (error) {
      if (
        axios.isAxiosError(error) &&
        error.response?.status === 401
      ) {
        localStorage.removeItem(TOKEN_KEY)
        setToken('')
        setProfile(null)
        setAuthStatus('signed_out')
        setEventError('Your session expired. Please sign in again.')
      } else {
        setEventError(getApiError(error))
      }
    } finally {
      setCreatingEvent(false)
    }
  }

  return (
    <main className="mx-auto min-h-[75vh] max-w-[1100px] px-5 py-8 sm:px-8 sm:py-12">
      <button
        type="button"
        onClick={onBack}
        className="mb-7 inline-flex items-center gap-2 rounded-xl border border-[rgba(247,247,244,0.14)] bg-[#131313] px-4 py-3 text-sm font-semibold text-[#A3A3A0] shadow-sm transition hover:border-[rgba(247,247,244,0.2)] hover:bg-[#1C1B1B]"
      >
        <ArrowLeft size={17} />
        Back to Spotly
      </button>

      <section className="overflow-hidden rounded-[28px] border border-[rgba(247,247,244,0.14)] bg-[#131313] shadow-sm">
        <div className="bg-gradient-to-br from-[#173d78] via-[#2864dc] to-[#6a9df0] px-7 py-9 text-white sm:px-10 sm:py-11">
          <div className="flex items-center gap-3">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/20 bg-[#131313]/15">
              <Ticket size={25} />
            </span>
            <div>
              <p className="text-xs font-bold tracking-[2px] text-blue-100">
                SPOTLY ORGANIZERS
              </p>
              <h1 className="mt-1 text-3xl font-extrabold tracking-tight sm:text-4xl">
                Organizer portal
              </h1>
            </div>
          </div>
          <p className="mt-5 max-w-2xl text-sm leading-7 text-blue-50">
            Create your event, define its first ticket tier, and prepare it
            for publication.
          </p>
        </div>

        <div className="p-6 sm:p-10">
          {authStatus === 'checking' && (
            <div className="flex items-center gap-3 rounded-xl bg-[#f2f6ff] p-5 text-sm font-medium text-[#A3A3A0]">
              <ShieldCheck size={19} />
              Verifying your account...
            </div>
          )}

          {authStatus === 'forbidden' && (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6">
              <div className="flex items-center gap-3 text-amber-800">
                <AlertCircle size={22} />
                <h2 className="text-lg font-bold">Organizer access required</h2>
              </div>
              <p className="mt-3 text-sm leading-6 text-amber-900">
                This account is registered as a customer. Organizer access
                requires an organizer account. Your existing account has not
                been changed.
              </p>
              <button
                type="button"
                onClick={handleSignOut}
                className="mt-5 rounded-xl bg-amber-800 px-5 py-3 text-sm font-semibold text-white hover:bg-amber-900"
              >
                Sign out and use another account
              </button>
            </div>
          )}

          {authStatus === 'signed_out' && (
            <div className="mx-auto max-w-[480px]">
              <div className="flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#1C1B1B] text-[#D7FF00]">
                  {authMode === 'register' ? (
                    <UserRound size={21} />
                  ) : (
                    <LogIn size={21} />
                  )}
                </span>
                <div>
                  <h2 className="text-xl font-extrabold text-[#F7F7F4]">
                    {authMode === 'register'
                      ? 'Create an organizer account'
                      : 'Welcome back'}
                  </h2>
                  <p className="mt-1 text-sm text-[#A3A3A0]">
                    {authMode === 'register'
                      ? 'Register to start creating events.'
                      : 'Sign in to manage your organizer workspace.'}
                  </p>
                </div>
              </div>

              <div className="mt-7 grid grid-cols-2 rounded-xl bg-[#f1f5fb] p-1">
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode('register')
                    setAuthError('')
                  }}
                  className={`rounded-lg px-3 py-2.5 text-sm font-semibold transition ${
                    authMode === 'register'
                      ? 'bg-[#131313] text-[#D7FF00] shadow-sm'
                      : 'text-[#A3A3A0]'
                  }`}
                >
                  Register
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode('login')
                    setAuthError('')
                  }}
                  className={`rounded-lg px-3 py-2.5 text-sm font-semibold transition ${
                    authMode === 'login'
                      ? 'bg-[#131313] text-[#D7FF00] shadow-sm'
                      : 'text-[#A3A3A0]'
                  }`}
                >
                  Sign in
                </button>
              </div>

              <form onSubmit={handleAuthentication} className="mt-6 space-y-5">
                <div>
                  <label
                    htmlFor="organizer-email"
                    className="mb-2 block text-sm font-semibold text-[#A3A3A0]"
                  >
                    Email address
                  </label>
                  <input
                    id="organizer-email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    className="w-full rounded-xl border border-[#dce6f3] bg-[#131313] px-4 py-3 text-sm text-[#F7F7F4] outline-none transition focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                    placeholder="you@example.com"
                  />
                </div>

                <div>
                  <label
                    htmlFor="organizer-password"
                    className="mb-2 block text-sm font-semibold text-[#A3A3A0]"
                  >
                    Password
                  </label>
                  <input
                    id="organizer-password"
                    type="password"
                    autoComplete={
                      authMode === 'register'
                        ? 'new-password'
                        : 'current-password'
                    }
                    minLength={8}
                    maxLength={72}
                    required
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    className="w-full rounded-xl border border-[#dce6f3] bg-[#131313] px-4 py-3 text-sm text-[#F7F7F4] outline-none transition focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                    placeholder="At least 8 characters"
                  />
                </div>

                {authError && (
                  <div className="flex gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                    <AlertCircle size={18} className="mt-0.5 shrink-0" />
                    <p>{authError}</p>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={authLoading}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#D7FF00] text-[#050505] px-5 py-3.5 text-sm font-bold text-white shadow-md shadow-blue-100 transition hover:bg-[#E4FF4D] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {authLoading
                    ? 'Please wait...'
                    : authMode === 'register'
                      ? 'Create organizer account'
                      : 'Sign in'}
                  {!authLoading && <LogIn size={17} />}
                </button>
              </form>

              <p className="mt-5 text-xs leading-5 text-[#A3A3A0]">
                Registration creates an organizer account. Admin accounts
                cannot be created through this form.
              </p>
            </div>
          )}

          {authStatus === 'authorized' && profile && (
            <div>
              <div className="flex flex-col gap-4 border-b border-[#edf1f6] pb-6 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-3">
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#eaf7f0] text-[#238354]">
                    <ShieldCheck size={22} />
                  </span>
                  <div>
                    <h2 className="text-lg font-extrabold text-[#F7F7F4]">
                      Organizer workspace
                    </h2>
                    <p className="mt-1 text-sm text-[#A3A3A0]">
                      {profile.email} · {profile.role}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-[#e1e9f4] px-4 py-2.5 text-sm font-semibold text-[#617895] transition hover:bg-[#f4f7fc]"
                >
                  <LogOut size={16} />
                  Sign out
                </button>
              </div>

              {profile.role === 'admin' ? (
                <EventModerationWorkspace
                  apiBaseUrl={apiBaseUrl}
                  token={token}
                  role="admin"
                />
              ) : (
                <>
                  <EventModerationWorkspace
                    apiBaseUrl={apiBaseUrl}
                    token={token}
                    role="organizer"
                    refreshKey={createdEvent?.id ?? ''}
                  />
              <div className="mt-7 grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
                <section>
                  <div className="flex items-center gap-2">
                    <ClipboardList size={20} className="text-[#D7FF00]" />
                    <h3 className="text-xl font-extrabold text-[#F7F7F4]">
                      Create an event
                    </h3>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-[#A3A3A0]">
                    Enter the event details and create its first ticket tier.
                  </p>

                  <form onSubmit={handleCreateEvent} className="mt-6 space-y-5">
                    <div>
                      <label htmlFor="event-title" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                        Event title
                      </label>
                      <input
                        id="event-title"
                        required
                        maxLength={255}
                        value={title}
                        onChange={(event) => setTitle(event.target.value)}
                        className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                        placeholder="e.g. Hyderabad Music Fest"
                      />
                    </div>

                    <div className="grid gap-5 sm:grid-cols-2">
                      <div>
                        <label htmlFor="event-city" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                          City
                        </label>
                        <input
                          id="event-city"
                          required
                          maxLength={100}
                          value={city}
                          onChange={(event) => setCity(event.target.value)}
                          className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                          placeholder="e.g. Hyderabad"
                        />
                      </div>
                      <div>
                        <label htmlFor="event-venue" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                          Venue
                        </label>
                        <input
                          id="event-venue"
                          required
                          maxLength={255}
                          value={venue}
                          onChange={(event) => setVenue(event.target.value)}
                          className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                          placeholder="Event venue"
                        />
                      </div>
                    </div>

                    <div>
                      <label htmlFor="event-start" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                        Event date and time
                      </label>
                      <input
                        id="event-start"
                        type="datetime-local"
                        required
                        value={startsAt}
                        onChange={(event) => setStartsAt(event.target.value)}
                        className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                      />
                      <p className="mt-2 text-xs text-[#A3A3A0]">
                        The time is interpreted in your device's local timezone.
                      </p>
                    </div>

                    <div>
                      <label htmlFor="event-description" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                        Event description
                      </label>
                      <textarea
                        id="event-description"
                        required
                        minLength={1}
                        maxLength={5000}
                        rows={4}
                        value={description}
                        onChange={(event) => setDescription(event.target.value)}
                        className="w-full resize-y rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                        placeholder="Tell people what your event is about..."
                      />
                    </div>

                    <div className="border-t border-[#edf1f6] pt-5">
                      <div className="flex items-center gap-2">
                        <Ticket size={19} className="text-[#D7FF00]" />
                        <h4 className="font-bold text-[#F7F7F4]">
                          Initial ticket tier
                        </h4>
                      </div>

                      <div className="mt-4 grid gap-5 sm:grid-cols-3">
                        <div>
                          <label htmlFor="tier-name" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                            Tier name
                          </label>
                          <input
                            id="tier-name"
                            required
                            maxLength={100}
                            value={tierName}
                            onChange={(event) => setTierName(event.target.value)}
                            className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                          />
                        </div>
                        <div>
                          <label htmlFor="tier-price" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                            Price (₹)
                          </label>
                          <input
                            id="tier-price"
                            type="number"
                            min="0"
                            max="21474836.47"
                            step="0.01"
                            required
                            value={priceRupees}
                            onChange={(event) => setPriceRupees(event.target.value)}
                            className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                          />
                        </div>
                        <div>
                          <label htmlFor="tier-capacity" className="mb-2 block text-sm font-semibold text-[#A3A3A0]">
                            Ticket capacity
                          </label>
                          <input
                            id="tier-capacity"
                            type="number"
                            min="1"
                            max="2147483647"
                            step="1"
                            required
                            value={capacity}
                            onChange={(event) => setCapacity(event.target.value)}
                            className="w-full rounded-xl border border-[#dce6f3] px-4 py-3 text-sm outline-none focus:border-[#3979ec] focus:ring-4 focus:ring-blue-100"
                          />
                        </div>
                      </div>
                    </div>

                    {eventError && (
                      <div className="flex gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                        <AlertCircle size={18} className="mt-0.5 shrink-0" />
                        <p>{eventError}</p>
                      </div>
                    )}

                    <button
                      type="submit"
                      disabled={creatingEvent}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#D7FF00] text-[#050505] px-5 py-3.5 text-sm font-bold text-white shadow-md shadow-blue-100 transition hover:bg-[#E4FF4D] disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
                    >
                      {creatingEvent ? 'Creating draft...' : 'Create draft event'}
                      <CalendarDays size={17} />
                    </button>
                  </form>
                </section>

                <aside className="space-y-4">
                  <div className="rounded-2xl border border-[#dce8fa] bg-[#f3f7ff] p-5">
                    <div className="flex items-center gap-2 text-[#D7FF00]">
                      <ShieldCheck size={19} />
                      <h3 className="font-bold">Draft workflow</h3>
                    </div>
                    <p className="mt-3 text-sm leading-6 text-[#617895]">
                      Newly created events are saved as drafts. They are not
                      shown in public event listings and cannot accept ticket
                      holds yet.
                    </p>
                  </div>

                  <div className="rounded-2xl border border-[rgba(247,247,244,0.14)] bg-[#131313] p-5">
                    <h3 className="font-bold text-[#F7F7F4]">What happens next?</h3>
                    <ol className="mt-3 space-y-3 text-sm leading-6 text-[#A3A3A0]">
                      <li>1. Create your event and initial ticket tier.</li>
                      <li>2. The backend saves the event as a draft.</li>
                      <li>3. Publishing requires a future publishing workflow.</li>
                    </ol>
                  </div>
                </aside>
              </div>

              {createdEvent && (
                <div className="mt-8 rounded-2xl border border-emerald-200 bg-emerald-50 p-6">
                  <div className="flex items-center gap-3 text-emerald-800">
                    <CheckCircle2 size={23} />
                    <h3 className="text-lg font-extrabold">Draft event created</h3>
                  </div>
                  <p className="mt-3 text-sm leading-6 text-emerald-900">
                    {createdEvent.title} was saved successfully. It is a draft,
                    not a published or bookable event.
                  </p>
                  <p className="mt-3 break-all text-xs text-emerald-800">
                    Event ID: {createdEvent.id}
                  </p>
                  <p className="mt-3 text-xs leading-5 text-emerald-800">
                    Spotly does not currently provide an event publishing
                    workflow or an organizer event-history endpoint.
                  </p>
                </div>
              )}
                </>
              )}
            </div>
          )}
        </div>
      </section>
    </main>
  )
}

