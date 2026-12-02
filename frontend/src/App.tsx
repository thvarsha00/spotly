import { useCallback, useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import {
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  CalendarDays,
  ChevronDown,
  Clock3,
  Heart,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  RefreshCw,
  Ticket,
  UserPlus,
  X,
} from 'lucide-react'
import './App.css'
import BookingPanel from './components/BookingPanel'
import OrganizerPortal from './components/OrganizerPortal'
import AuthPage from './components/AuthPage'
import SpotlyLogo from './components/SpotlyLogo'
import HomePage from './components/HomePage'
import MyBookings from './components/MyBookings'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

type TicketTier = {
  id: string
  name: string
  price_paise: number
  available_quantity: number
  is_available: boolean
}

type Event = {
  id: string
  title: string
  city: string
  venue: string
  starts_at: string
  description: string
  category?: string
  ticket_tiers: TicketTier[]
}

type EventListResponse = {
  total: number
  limit: number
  offset: number
  items: Event[]
}

type UserProfile = {
  id: string
  email: string
  role: string
  created_at: string
}

const getEventImage = (event: Event): string => {
  const title = event.title.toLowerCase()

  if (title.includes('music')) {
    return 'https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=1000&auto=format&fit=crop&q=85'
  }

  if (title.includes('tech')) {
    return 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=1000&auto=format&fit=crop&q=85'
  }

  if (title.includes('comedy')) {
    return 'https://images.unsplash.com/photo-1585699324551-f6c309eedeca?w=1000&auto=format&fit=crop&q=85'
  }

  if (title.includes('canvas') || title.includes('art')) {
    return 'https://images.unsplash.com/photo-1577083552431-6e5fd01aa342?w=1000&auto=format&fit=crop&q=85'
  }

  return 'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1000&auto=format&fit=crop&q=85'
}

const formatPrice = (pricePaise: number) =>
  `₹${(pricePaise / 100).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`

const formatEventDate = (dateString: string) =>
  new Intl.DateTimeFormat('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(dateString))

const formatEventTime = (dateString: string) =>
  new Intl.DateTimeFormat('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: 'Asia/Kolkata',
  }).format(new Date(dateString))

const getDateParts = (dateString: string) => {
  const parts = new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    timeZone: 'Asia/Kolkata',
  }).formatToParts(new Date(dateString))

  return {
    day: parts.find((part) => part.type === 'day')?.value ?? '',
    month: parts.find((part) => part.type === 'month')?.value.toUpperCase() ?? '',
  }
}

const getStartingPrice = (event: Event): number | null => {
  const availableTiers = event.ticket_tiers.filter(
    (tier) => tier.is_available && tier.available_quantity > 0,
  )

  if (availableTiers.length === 0) return null

  return Math.min(...availableTiers.map((tier) => tier.price_paise))
}

function EventDetailsRoute({
  events,
  authToken,
  onRefreshEvent,
  onRequestAuth,
  onSignedOut,
}: {
  events: Event[]
  authToken: string
  onRefreshEvent: (eventId: string) => Promise<Event | null>
  onRequestAuth: () => void
  onSignedOut: () => void
}) {
  const { eventId } = useParams<{ eventId: string }>()
  const navigate = useNavigate()
  const [directEvent, setDirectEvent] = useState<Event | null>(null)
  const [fetching, setFetching] = useState(false)
  const [notFound, setNotFound] = useState(false)

  const cachedEvent = useMemo(
    () => events.find((e) => e.id === eventId) ?? null,
    [events, eventId],
  )

  const event = cachedEvent ?? directEvent

  useEffect(() => {
    if (!eventId) return
    let active = true

    const load = async () => {
      if (!cachedEvent) setFetching(true)
      const fresh = await onRefreshEvent(eventId)
      if (!active) return
      if (fresh) {
        setDirectEvent(fresh)
        setNotFound(false)
      } else if (!cachedEvent) {
        setNotFound(true)
      }
      setFetching(false)
    }

    void load()

    // Modest 15s polling while event details page is open
    const interval = window.setInterval(() => {
      void onRefreshEvent(eventId)
    }, 15000)

    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [eventId, cachedEvent, onRefreshEvent])

  if (fetching && !event) {
    return (
      <main className="mx-auto min-h-[75vh] max-w-[1280px] px-5 py-16 text-center sm:px-8">
        <RefreshCw size={30} className="mx-auto animate-spin text-[#D7FF00]" />
        <h1 className="mt-4 font-editorial text-4xl text-[#F7F7F4]">
          LOADING EVENT
        </h1>
      </main>
    )
  }

  if (notFound || !event) {
    return (
      <main className="mx-auto min-h-[75vh] max-w-[1280px] px-5 py-20 text-center sm:px-8">
        <p className="section-eyebrow">404</p>
        <h1 className="mt-2 font-editorial text-5xl text-[#F7F7F4]">
          EVENT NOT FOUND
        </h1>
        <p className="mt-3 text-sm text-[#A3A3A0]">
          This event may have been removed or is not currently published.
        </p>
        <button
          type="button"
          onClick={() => navigate('/')}
          className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-5 py-3 text-xs font-bold uppercase tracking-wider text-[#050505] hover:bg-[#E4FF4D]"
        >
          <ArrowLeft size={15} /> Back to Discover
        </button>
      </main>
    )
  }

  return (
    <main className="mx-auto min-h-[75vh] max-w-[1280px] px-5 py-8 sm:px-8 sm:py-12">
      <button
        type="button"
        onClick={() => navigate(-1)}
        className="mb-7 inline-flex items-center gap-2 rounded-lg border border-[rgba(247,247,244,0.16)] bg-[#131313] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] transition hover:border-[#D7FF00] hover:text-[#D7FF00]"
      >
        <ArrowLeft size={16} />
        Back to events
      </button>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_380px] lg:gap-10">
        <div className="min-w-0">
          <div className="relative flex h-[280px] items-end overflow-hidden rounded-xl border border-[rgba(247,247,244,0.16)] bg-[#131313] p-7 sm:h-[380px] lg:h-[440px]">
            <img
              src={getEventImage(event)}
              alt={event.title}
              className="absolute inset-0 h-full w-full object-cover"
              onError={(e) => {
                e.currentTarget.onerror = null
                e.currentTarget.src =
                  'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1000&auto=format&fit=crop&q=85'
              }}
            />
            <div className="absolute inset-0 bg-gradient-to-t from-[#050505] via-[#050505]/45 to-transparent" />

            <div className="relative z-10">
              <span className="inline-flex rounded bg-[#D7FF00] px-3 py-1 text-[11px] font-extrabold uppercase tracking-[0.16em] text-[#050505]">
                {event.category ?? 'LIVE EVENT'}
              </span>
              <p className="mt-3 flex items-center gap-2 text-sm font-semibold text-[#F7F7F4]">
                <MapPin size={15} className="text-[#D7FF00]" />
                {event.city}, India
              </p>
            </div>
          </div>

          <div className="mt-8">
            <p className="section-eyebrow">EVENT DETAILS</p>

            <h1 className="mt-2 font-editorial text-5xl uppercase tracking-wide text-[#F7F7F4] sm:text-6xl">
              {event.title}
            </h1>

            <p className="mt-4 max-w-2xl whitespace-pre-line text-sm leading-7 text-[#A3A3A0] sm:text-base">
              {event.description}
            </p>
          </div>

          <section className="mt-10">
            <h2 className="font-editorial text-3xl tracking-wide text-[#F7F7F4]">
              EVENT INFORMATION
            </h2>

            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="flex gap-4 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-[#1C1B1B] text-[#D7FF00]">
                  <CalendarDays size={22} />
                </span>
                <div className="min-w-0">
                  <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#A3A3A0]">
                    Date and time
                  </p>
                  <p className="mt-1.5 text-sm font-bold leading-6 text-[#F7F7F4]">
                    {formatEventDate(event.starts_at)}
                  </p>
                  <p className="mt-0.5 text-sm text-[#A3A3A0]">
                    {formatEventTime(event.starts_at)} IST
                  </p>
                </div>
              </div>

              <div className="flex gap-4 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-[#1C1B1B] text-[#D7FF00]">
                  <MapPin size={22} />
                </span>
                <div className="min-w-0">
                  <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#A3A3A0]">
                    Venue
                  </p>
                  <p className="mt-1.5 text-sm font-bold leading-6 text-[#F7F7F4]">
                    {event.venue}
                  </p>
                  <p className="mt-0.5 text-sm text-[#A3A3A0]">
                    {event.city}, India
                  </p>
                </div>
              </div>
            </div>
          </section>

          <section className="mt-8 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5 sm:p-6">
            <h2 className="font-editorial text-2xl tracking-wide text-[#F7F7F4]">
              ABOUT THIS EVENT
            </h2>
            <p className="mt-3 whitespace-pre-line text-sm leading-7 text-[#A3A3A0]">
              {event.description}
            </p>
          </section>
        </div>

        <BookingPanel
          eventId={event.id}
          eventTitle={event.title}
          eventCity={event.city}
          eventVenue={event.venue}
          eventStartsAt={event.starts_at}
          ticketTiers={event.ticket_tiers}
          apiBaseUrl={API_BASE_URL}
          authToken={authToken}
          onRequestAuth={onRequestAuth}
          onSignedOut={onSignedOut}
          onViewBookings={() => navigate('/bookings')}
          onInventoryChanged={() => {
            void onRefreshEvent(event.id)
          }}
        />
      </div>
    </main>
  )
}

function App() {
  const navigate = useNavigate()
  const location = useLocation()

  const [events, setEvents] = useState<Event[]>([])
  const [totalEvents, setTotalEvents] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const [searchQuery, setSearchQuery] = useState('')
  const [locationQuery, setLocationQuery] = useState('')
  const [selectedCity, setSelectedCity] = useState('All cities')
  const [savedEvents, setSavedEvents] = useState<string[]>([])
  const [currentUserId, setCurrentUserId] = useState<string | null>(null)
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [profileMenuOpen, setProfileMenuOpen] = useState(false)
  const [wishlistLoadedForUser, setWishlistLoadedForUser] = useState<string | null>(null)

  const [authToken, setAuthToken] = useState(
    () => localStorage.getItem('spotly_access_token') ?? '',
  )

  // Resolve the account ID from the authenticated session.
  useEffect(() => {
    let active = true
    if (!authToken) {
      return () => {
        active = false
      }
    }


    const loadProfile = async () => {
      try {
        const response = await axios.get<UserProfile>(
          `${API_BASE_URL}/auth/me`,
          {
            headers: { Authorization: `Bearer ${authToken}` },
            timeout: 10000,
          },
        )

        if (active) {
          setProfile(response.data)
          setCurrentUserId(response.data.id)
        }
      } catch {
        if (active) {
          setProfile(null)
          localStorage.removeItem('spotly_access_token')
          setAuthToken('')
        }
      }
    }

    void loadProfile()

    return () => {
      active = false
    }
  }, [authToken])

  // Load only the wishlist belonging to the authenticated account.
  useEffect(() => {
    if (!currentUserId) {
      return
    }

    let saved: string[] = []

    try {
      const stored = localStorage.getItem(`spotly_saved_events:${currentUserId}`)
      if (stored) {
        const parsed: unknown = JSON.parse(stored)
        if (Array.isArray(parsed)) {
          saved = parsed.filter((id): id is string => typeof id === 'string')
        }
      }
    } catch {
      saved = []
    }

    setSavedEvents(saved)
    setWishlistLoadedForUser(currentUserId)
  }, [currentUserId])

  // Never save until the wishlist for this exact account has loaded.
  useEffect(() => {
    if (!currentUserId || wishlistLoadedForUser !== currentUserId) return

    try {
      localStorage.setItem(
        `spotly_saved_events:${currentUserId}`,
        JSON.stringify(savedEvents),
      )
    } catch {
      // Ignore storage errors.
    }
  }, [currentUserId, wishlistLoadedForUser, savedEvents])

  // The old key was shared by every account and cannot be safely attributed.
  useEffect(() => {
    localStorage.removeItem('spotly_saved_events')
  }, [])

  const fetchEvents = useCallback(async () => {
    try {
      const response = await axios.get<EventListResponse>(
        `${API_BASE_URL}/events`,
        {
          params: { limit: 100, offset: 0 },
          timeout: 10000,
        },
      )
      setEvents(response.data.items)
      setTotalEvents(response.data.total)
      setError(null)
    } catch (err) {
      if (axios.isAxiosError(err)) {
        if (err.code === 'ECONNABORTED') {
          setError('The server took too long to respond. Please try again.')
        } else if (err.response) {
          setError(
            `The server returned an error (${err.response.status}). Please try again.`,
          )
        } else {
          setError(
            'Unable to connect to Spotly. Make sure the backend server is running.',
          )
        }
      } else {
        setError('Something went wrong while loading events.')
      }
      setEvents([])
      setTotalEvents(0)
    } finally {
      setLoading(false)
    }
  }, [])

  const refreshEventById = useCallback(async (eventId: string): Promise<Event | null> => {
    try {
      const response = await axios.get<Event>(
        `${API_BASE_URL}/events/${eventId}`,
        { timeout: 10000 },
      )
      const freshEvent = response.data
      setEvents((prev) => {
        const exists = prev.some((e) => e.id === freshEvent.id)
        if (!exists) return [...prev, freshEvent]
        return prev.map((e) => (e.id === freshEvent.id ? freshEvent : e))
      })
      return freshEvent
    } catch {
      return null
    }
  }, [])

  useEffect(() => {
    void fetchEvents()
  }, [fetchEvents])

  // Handle hash scrolling after navigating to `/`
  useEffect(() => {
    if (location.pathname === '/' && location.hash) {
      const targetId = location.hash.slice(1)
      window.setTimeout(() => {
        document.getElementById(targetId)?.scrollIntoView({ behavior: 'smooth' })
      }, 60)
    }
  }, [location.pathname, location.hash])

  const refreshEvents = () => {
    setLoading(true)
    setError(null)
    void fetchEvents()
  }

  const handleAuthenticated = (token: string, role: string) => {
    setProfile(null)
    setProfileMenuOpen(false)
    setCurrentUserId(null)
    setSavedEvents([])
    setWishlistLoadedForUser(null)
    setAuthToken(token)

    if (role === 'organizer' || role === 'admin') {
      navigate('/organizer')
      return
    }
    navigate('/')
  }

  const handleSignedOut = () => {
    setProfile(null)
    setProfileMenuOpen(false)
    localStorage.removeItem('spotly_access_token')
    setCurrentUserId(null)
    setSavedEvents([])
    setWishlistLoadedForUser(null)
    setAuthToken('')
    setMobileMenuOpen(false)
    navigate('/login')
  }

  const cities = useMemo(
    () => ['All cities', ...Array.from(new Set(events.map((event) => event.city))).sort()],
    [events],
  )

  const filteredEvents = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    const loc = locationQuery.trim().toLowerCase()

    return events.filter((event) => {
      const matchesSearch =
        !query ||
        event.title.toLowerCase().includes(query) ||
        event.description.toLowerCase().includes(query) ||
        event.venue.toLowerCase().includes(query) ||
        event.city.toLowerCase().includes(query)

      const matchesLocation =
        !loc ||
        event.city.toLowerCase().includes(loc) ||
        event.venue.toLowerCase().includes(loc)

      const matchesCity =
        selectedCity === 'All cities' || event.city === selectedCity

      return matchesSearch && matchesLocation && matchesCity
    })
  }, [events, searchQuery, locationQuery, selectedCity])

  const savedEventItems = useMemo(
    () => events.filter((event) => savedEvents.includes(event.id)),
    [events, savedEvents],
  )

  const toggleSaved = (eventId: string) => {
    setSavedEvents((current) =>
      current.includes(eventId)
        ? current.filter((id) => id !== eventId)
        : [...current, eventId],
    )
  }

  const clearFilters = () => {
    setSearchQuery('')
    setLocationQuery('')
    setSelectedCity('All cities')
  }

  const navigateToHomeSection = (sectionId?: string) => {
    setMobileMenuOpen(false)
    if (sectionId) {
      navigate(`/#${sectionId}`)
      if (location.pathname === '/') {
        document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth' })
      }
    } else {
      navigate('/')
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }

  return (
    <div className="min-h-screen bg-[#050505] text-[#F7F7F4]">
      <header className="spotly-site-header sticky top-0 z-50 border-b">
        <div className="mx-auto flex h-[76px] max-w-[1280px] items-center justify-between px-4 sm:px-8">
          <Link
            to="/"
            onClick={() => setMobileMenuOpen(false)}
            className="flex items-center gap-2.5"
            aria-label="Spotly home"
          >
            <SpotlyLogo size="md" />
          </Link>

          <nav className="hidden items-center gap-7 lg:flex">
            <button
              type="button"
              onClick={() => navigateToHomeSection()}
              className={`spotly-nav-link ${
                location.pathname === '/' && !location.hash
                  ? 'spotly-nav-link-active'
                  : ''
              }`}
            >
              Discover
            </button>
            <button
              type="button"
              onClick={() => navigateToHomeSection('home-events')}
              className="spotly-nav-link"
            >
              Explore
            </button>
            <button
              type="button"
              onClick={() => navigateToHomeSection('cities')}
              className="spotly-nav-link"
            >
              Cities
            </button>
            <button
              type="button"
              onClick={() => navigateToHomeSection('about')}
              className="spotly-nav-link"
            >
              About
            </button>
          </nav>

          <div className="hidden items-center gap-2.5 md:flex">
            <Link
              to="/saved"
              aria-label={`View ${savedEventItems.length} saved events`}
              className="spotly-header-btn inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
            >
              <Heart size={15} />
              <span>Saved</span>
              {savedEventItems.length > 0 && (
                <span className="flex h-5 min-w-5 items-center justify-center rounded bg-[#D7FF00] px-1.5 text-[10px] font-extrabold text-[#050505]">
                  {savedEventItems.length}
                </span>
              )}
            </Link>

            <Link
              to={authToken ? '/bookings' : '/login'}
              className="spotly-header-btn inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
            >
              <Ticket size={15} />
              <span>My bookings</span>
            </Link>

            <Link
              to="/organizer"
              className="spotly-header-btn inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
            >
              Host
            </Link>

            {authToken ? (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setProfileMenuOpen((open) => !open)}
                  aria-label="Open account menu"
                  aria-expanded={profileMenuOpen}
                  className="spotly-header-btn inline-flex items-center gap-2 rounded-xl px-2.5 py-1.5"
                >
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#D7FF00] text-sm font-black uppercase text-[#050505]">
                    {profile?.email?.charAt(0) ?? 'U'}
                  </span>
                  <span className="max-w-[110px] truncate text-xs font-bold text-[#F7F7F4]">
                    {profile?.email?.split('@')[0] ?? 'Account'}
                  </span>
                  <ChevronDown
                    size={14}
                    className={profileMenuOpen ? 'rotate-180 transition-transform' : 'transition-transform'}
                  />
                </button>

                {profileMenuOpen && (
                  <div className="absolute right-0 top-full z-50 mt-3 w-64 overflow-hidden rounded-xl border border-[#30302D] bg-[#111110] p-2 shadow-2xl">
                    <div className="border-b border-[#30302D] px-3 py-3">
                      <p className="truncate text-sm font-bold text-[#F7F7F4]">
                        {profile?.email ?? 'Loading account...'}
                      </p>
                      <p className="mt-1 text-[10px] font-bold uppercase tracking-widest text-[#A3A3A0]">
                        {profile?.role ?? 'Account'}
                      </p>
                    </div>

                    <Link
                      to="/profile"
                      onClick={() => setProfileMenuOpen(false)}
                      className="block rounded-lg px-3 py-3 text-sm text-[#F7F7F4] transition hover:bg-[#242421]"
                    >
                      My Profile
                    </Link>
                    <Link
                      to="/bookings"
                      onClick={() => setProfileMenuOpen(false)}
                      className="block rounded-lg px-3 py-3 text-sm text-[#F7F7F4] transition hover:bg-[#242421]"
                    >
                      My Bookings
                    </Link>
                    <Link
                      to="/saved"
                      onClick={() => setProfileMenuOpen(false)}
                      className="block rounded-lg px-3 py-3 text-sm text-[#F7F7F4] transition hover:bg-[#242421]"
                    >
                      Saved Events
                    </Link>

                    <div className="my-1 border-t border-[#30302D]" />
                    <button
                      type="button"
                      onClick={handleSignedOut}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-3 text-left text-sm font-semibold text-[#F000A8] transition hover:bg-[#242421]"
                    >
                      <LogOut size={15} />
                      Log out
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <>
                <Link
                  to="/login"
                  className="spotly-header-btn inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
                >
                  <LogIn size={14} />
                  Log in
                </Link>
                <Link
                  to="/signup"
                  className="spotly-header-cta inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs"
                >
                  <UserPlus size={14} />
                  Sign up
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="spotly-header-btn inline-flex h-10 w-10 items-center justify-center rounded-lg md:hidden"
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>

        {/* Mobile Navigation Drawer */}
        {mobileMenuOpen && (
          <div className="border-t border-[rgba(247,247,244,0.12)] bg-[#131313] px-5 py-4 md:hidden">
            <div className="flex flex-col gap-2">
              <button
                type="button"
                onClick={() => navigateToHomeSection()}
                className="rounded-lg px-3 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                Discover
              </button>
              <button
                type="button"
                onClick={() => navigateToHomeSection('home-events')}
                className="rounded-lg px-3 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                Explore events
              </button>
              <button
                type="button"
                onClick={() => navigateToHomeSection('cities')}
                className="rounded-lg px-3 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                Cities
              </button>
              <Link
                to="/saved"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-lg px-3 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                Saved ({savedEventItems.length})
              </Link>
              <Link
                to={authToken ? '/bookings' : '/login'}
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-lg px-3 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                My bookings
              </Link>
              <Link
                to="/organizer"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-lg px-3 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
              >
                Host an event
              </Link>
              {authToken ? (
                <>
                  <div className="flex items-center gap-3 rounded-xl border border-[#30302D] bg-[#111110] p-3">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#D7FF00] text-base font-black uppercase text-[#050505]">
                      {profile?.email?.charAt(0) ?? 'U'}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-[#F7F7F4]">
                        {profile?.email ?? 'Loading account...'}
                      </p>
                      <p className="mt-1 text-[10px] font-bold uppercase tracking-widest text-[#A3A3A0]">
                        {profile?.role ?? 'Account'}
                      </p>
                    </div>
                  </div>
                  <Link
                    to="/profile"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-lg px-3 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-[#F7F7F4] hover:bg-[#1C1B1B]"
                  >
                    My Profile
                  </Link>
                  <button
                    type="button"
                    onClick={handleSignedOut}
                    className="rounded-lg px-3 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-[#F000A8] hover:bg-[#1C1B1B]"
                  >
                    Log out
                  </button>
                </>
              ) : (
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Link
                    to="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="spotly-header-btn rounded-lg py-2.5 text-center text-xs font-bold uppercase tracking-wider"
                  >
                    Log in
                  </Link>
                  <Link
                    to="/signup"
                    onClick={() => setMobileMenuOpen(false)}
                    className="spotly-header-cta rounded-lg py-2.5 text-center text-xs"
                  >
                    Sign up
                  </Link>
                </div>
              )}
            </div>
          </div>
        )}
      </header>

      <Routes>
        <Route
          path="/"
          element={
            <HomePage
              events={events}
              filteredEvents={filteredEvents}
              cities={cities}
              totalEvents={totalEvents}
              loading={loading}
              error={error}
              searchQuery={searchQuery}
              locationQuery={locationQuery}
              selectedCity={selectedCity}
              savedEventIds={savedEvents}
              onSearchChange={setSearchQuery}
              onLocationChange={setLocationQuery}
              onCityChange={setSelectedCity}
              onToggleSaved={toggleSaved}
              onOpenEvent={(event) => navigate(`/events/${event.id}`)}
              onClearFilters={clearFilters}
              onRefresh={refreshEvents}
              onHostEvent={() => navigate('/organizer')}
            />
          }
        />

        <Route
          path="/events/:eventId"
          element={
            <EventDetailsRoute
              events={events}
              authToken={authToken}
              onRefreshEvent={refreshEventById}
              onRequestAuth={() => navigate('/login')}
              onSignedOut={handleSignedOut}
            />
          }
        />

        <Route
          path="/saved"
          element={
            <main className="min-h-[70vh] bg-[#050505]">
              <section className="mx-auto max-w-[1280px] px-5 py-14 sm:px-8 sm:py-16">
                <div className="mb-10 flex flex-wrap items-end justify-between gap-5">
                  <div>
                    <p className="section-eyebrow">YOUR COLLECTION</p>
                    <h1 className="section-title mt-2">SAVED EVENTS</h1>
                    <p className="mt-3 text-sm text-[#A3A3A0]">
                      The experiences you want to come back to.
                    </p>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="rounded border border-[rgba(247,247,244,0.16)] bg-[#131313] px-4 py-2 text-xs font-bold uppercase tracking-wider text-[#D7FF00]">
                      {savedEventItems.length} saved
                    </span>

                    <button
                      type="button"
                      onClick={() => {
                        clearFilters()
                        navigate('/')
                      }}
                      className="inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                    >
                      Discover events <ArrowRight size={15} />
                    </button>
                  </div>
                </div>

                {savedEventItems.length > 0 ? (
                  <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                    {savedEventItems.map((event) => {
                      const dateParts = getDateParts(event.starts_at)
                      const startingPrice = getStartingPrice(event)

                      return (
                        <article key={event.id} className="event-card group">
                          <div className="event-image-wrap">
                            <img
                              src={getEventImage(event)}
                              alt={event.title}
                              className="event-image"
                              loading="lazy"
                            />
                            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#050505]/85 to-transparent" />
                            <span className="event-category">
                              {event.category ?? 'EVENT'}
                            </span>
                            <button
                              type="button"
                              onClick={() => toggleSaved(event.id)}
                              aria-label="Remove from saved events"
                              aria-pressed="true"
                              className="save-button save-button-active"
                            >
                              <Heart size={16} fill="currentColor" />
                            </button>
                            <div className="event-date-badge">
                              <strong>{dateParts.day}</strong>
                              <span>{dateParts.month}</span>
                            </div>
                          </div>

                          <div className="p-5">
                            <div className="flex items-center gap-2 text-xs font-semibold text-[#D7FF00]">
                              <CalendarDays size={14} />
                              {formatEventDate(event.starts_at)}
                            </div>

                            <h2 className="mt-3 font-editorial text-3xl tracking-wide text-[#F7F7F4] transition group-hover:text-[#D7FF00]">
                              {event.title}
                            </h2>

                            <div className="mt-3 space-y-2 text-sm text-[#A3A3A0]">
                              <div className="flex items-start gap-2">
                                <MapPin size={15} className="mt-0.5 shrink-0" />
                                <span>
                                  {event.venue}, {event.city}
                                </span>
                              </div>
                              <div className="flex items-center gap-2">
                                <Clock3 size={15} className="shrink-0" />
                                <span>{formatEventTime(event.starts_at)} IST</span>
                              </div>
                            </div>

                            <div className="mt-5 flex items-center justify-between border-t border-[rgba(247,247,244,0.1)] pt-4">
                              <div>
                                <span className="text-[11px] font-medium uppercase tracking-wider text-[#A3A3A0]">
                                  {startingPrice === null ? 'Status' : 'From'}
                                </span>
                                <p className="mt-0.5 text-lg font-extrabold text-[#F7F7F4]">
                                  {startingPrice === null
                                    ? 'Sold out'
                                    : formatPrice(startingPrice)}
                                </p>
                              </div>

                              <button
                                type="button"
                                onClick={() => navigate(`/events/${event.id}`)}
                                className="inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                              >
                                View details <ArrowRight size={14} />
                              </button>
                            </div>
                          </div>
                        </article>
                      )
                    })}
                  </div>
                ) : (
                  <div className="rounded-xl border border-dashed border-[rgba(247,247,244,0.2)] bg-[#131313] px-6 py-20 text-center">
                    <Heart size={30} className="mx-auto text-[#D7FF00]" />
                    <h2 className="mt-5 font-editorial text-3xl text-[#F7F7F4]">
                      YOUR COLLECTION IS WAITING
                    </h2>
                    <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[#A3A3A0]">
                      You haven't saved any events yet. Explore Spotly and tap
                      the heart on an event you love.
                    </p>
                    <button
                      type="button"
                      onClick={() => navigate('/')}
                      className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-5 py-3 text-xs font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                    >
                      Explore events <ArrowRight size={16} />
                    </button>
                  </div>
                )}
              </section>
            </main>
          }
        />

        <Route
          path="/bookings"
          element={
            authToken ? (
              <MyBookings
                apiBaseUrl={API_BASE_URL}
                token={authToken}
                onBack={() => navigate('/')}
                onSignedOut={handleSignedOut}
                onInventoryChanged={() => {
                  void fetchEvents()
                }}
              />
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />
        <Route
          path="/profile"
          element={
            authToken ? (
              <main className="min-h-[70vh] bg-[#050505] px-5 py-14 sm:px-8 sm:py-20">
                <section className="mx-auto max-w-3xl">
                  <p className="section-eyebrow">YOUR ACCOUNT</p>
                  <h1 className="section-title mt-2">MY PROFILE</h1>
                  <p className="mt-3 text-sm text-[#A3A3A0]">
                    View your Spotly account information.
                  </p>

                  <div className="mt-10 rounded-2xl border border-[#30302D] bg-[#111110] p-6 sm:p-8">
                    {profile ? (
                      <>
                        <div className="flex items-center gap-4 border-b border-[#30302D] pb-7">
                          <span className="flex h-16 w-16 items-center justify-center rounded-full bg-[#D7FF00] text-2xl font-black uppercase text-[#050505]">
                            {profile.email.charAt(0)}
                          </span>
                          <div className="min-w-0">
                            <h2 className="break-all text-lg font-bold text-[#F7F7F4]">
                              {profile.email}
                            </h2>
                            <p className="mt-1 text-xs uppercase tracking-widest text-[#A3A3A0]">
                              {profile.role} account
                            </p>
                          </div>
                        </div>

                        <div className="grid gap-6 pt-7 sm:grid-cols-2">
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-widest text-[#A3A3A0]">
                              Email address
                            </p>
                            <p className="mt-2 break-all text-sm text-[#F7F7F4]">
                              {profile.email}
                            </p>
                          </div>
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-widest text-[#A3A3A0]">
                              Account role
                            </p>
                            <p className="mt-2 text-sm capitalize text-[#F7F7F4]">
                              {profile.role}
                            </p>
                          </div>
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-widest text-[#A3A3A0]">
                              Member since
                            </p>
                            <p className="mt-2 text-sm text-[#F7F7F4]">
                              {new Date(profile.created_at).toLocaleDateString('en-IN', {
                                day: 'numeric',
                                month: 'long',
                                year: 'numeric',
                              })}
                            </p>
                          </div>
                        </div>
                      </>
                    ) : (
                      <p className="py-8 text-sm text-[#A3A3A0]">
                        Loading your account details...
                      </p>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => navigate('/')}
                    className="mt-7 text-xs font-bold uppercase tracking-widest text-[#D7FF00] hover:text-[#E4FF4D]"
                  >
                    Back to events
                  </button>
                </section>
              </main>
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />

        <Route
          path="/organizer"
          element={
            <OrganizerPortal
              apiBaseUrl={API_BASE_URL}
              onBack={() => navigate('/')}
            />
          }
        />

        <Route
          path="/login"
          element={
            <AuthPage
              apiBaseUrl={API_BASE_URL}
              initialRole="customer"
              initialMode="login"
              onBack={() => navigate(-1)}
              onAuthenticated={handleAuthenticated}
            />
          }
        />

        <Route
          path="/signup"
          element={
            <AuthPage
              apiBaseUrl={API_BASE_URL}
              initialRole="customer"
              initialMode="register"
              onBack={() => navigate(-1)}
              onAuthenticated={handleAuthenticated}
            />
          }
        />

        <Route
          path="*"
          element={
            <main className="mx-auto min-h-[70vh] max-w-[1280px] px-5 py-20 text-center sm:px-8">
              <p className="section-eyebrow">404</p>
              <h1 className="mt-2 font-editorial text-5xl text-[#F7F7F4]">
                PAGE NOT FOUND
              </h1>
              <p className="mt-3 text-sm text-[#A3A3A0]">
                The page you requested does not exist.
              </p>
              <Link
                to="/"
                className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-5 py-3 text-xs font-bold uppercase tracking-wider text-[#050505] hover:bg-[#E4FF4D]"
              >
                Back to Discover <ArrowRight size={15} />
              </Link>
            </main>
          }
        />
      </Routes>

      <footer id="about" className="border-t border-[rgba(247,247,244,0.12)] bg-[#050505]">
        <div className="mx-auto grid max-w-[1280px] gap-10 px-5 py-12 sm:px-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <Link to="/" className="inline-flex items-center gap-2.5" aria-label="Spotly home">
              <SpotlyLogo size="sm" />
            </Link>
            <p className="mt-4 max-w-sm text-sm leading-6 text-[#A3A3A0]">
              Sonic Editorial event discovery and atomic ticket reservations across India.
            </p>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#D7FF00]">
              Platform
            </p>
            <ul className="mt-3 space-y-2 text-sm text-[#A3A3A0]">
              <li>
                <button type="button" onClick={() => navigateToHomeSection('home-events')} className="hover:text-[#F7F7F4]">
                  Explore events
                </button>
              </li>
              <li>
                <button type="button" onClick={() => navigateToHomeSection('cities')} className="hover:text-[#F7F7F4]">
                  Cities
                </button>
              </li>
              <li>
                <Link to="/bookings" className="hover:text-[#F7F7F4]">
                  My bookings
                </Link>
              </li>
            </ul>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#D7FF00]">
              Legal
            </p>
            <p className="mt-3 text-xs text-[#A3A3A0]">
              © 2026 Spotly. All rights reserved.
            </p>
          </div>
        </div>
      </footer>
    </div>
  )
}

export default App








