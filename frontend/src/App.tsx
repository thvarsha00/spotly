import { useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import {
  ArrowRight,
  ArrowLeft,
  CalendarDays,
  Heart,
  MapPin,
  RefreshCw,
  Clock3,
  Ticket,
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

const getEventImage = (event: Event): string => {
  const title = event.title.toLowerCase()

  if (title.includes("music")) {
    return "https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=1000&auto=format&fit=crop&q=85"
  }

  if (title.includes("tech")) {
    return "https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=1000&auto=format&fit=crop&q=85"
  }

  if (title.includes("comedy")) {
    return "https://images.unsplash.com/photo-1585699324551-f6c309eedeca?w=1000&auto=format&fit=crop&q=85"
  }

  if (title.includes("canvas") || title.includes("art")) {
    return "https://images.unsplash.com/photo-1577083552431-6e5fd01aa342?w=1000&auto=format&fit=crop&q=85"
  }

  return "https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1000&auto=format&fit=crop&q=85"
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

function EventDetails({
  event,
  onBack,
  authToken,
  onRequestAuth,
  onSignedOut,
}: {
  event: Event
  onBack: () => void
  authToken: string
  onRequestAuth: () => void
  onSignedOut: () => void
}) {
  return (
    <main className="mx-auto min-h-[75vh] max-w-[1280px] px-5 py-8 sm:px-8 sm:py-12">
      <button
        type="button"
        onClick={onBack}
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
                LIVE EVENT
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
          ticketTiers={event.ticket_tiers}
          apiBaseUrl={API_BASE_URL}
          authToken={authToken}
          onRequestAuth={onRequestAuth}
          onSignedOut={onSignedOut}
        />
      </div>
    </main>
  )
}

function App() {
  const [events, setEvents] = useState<Event[]>([])
  const [totalEvents, setTotalEvents] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [locationQuery, setLocationQuery] = useState('')
  const [selectedCity, setSelectedCity] = useState('All cities')
  const [savedEvents, setSavedEvents] = useState<string[]>(() => {
    try {
      const stored = localStorage.getItem('spotly_saved_events')
      if (!stored) return []

      const parsed: unknown = JSON.parse(stored)

      return Array.isArray(parsed)
        ? parsed.filter((id): id is string => typeof id === 'string')
        : []
    } catch {
      return []
    }
  })
  const [selectedEvent, setSelectedEvent] = useState<Event | null>(null)
  const [showOrganizerPortal, setShowOrganizerPortal] = useState(false)
  const [showSavedEvents, setShowSavedEvents] = useState(false)
  const [showMyBookings, setShowMyBookings] = useState(false)
  const [authIntent, setAuthIntent] = useState<'customer' | 'organizer' | null>(null)
  const [authToken, setAuthToken] = useState(
    () => localStorage.getItem('spotly_access_token') ?? '',
  )

  const requestAuth = (role: 'customer' | 'organizer') => {
    setShowOrganizerPortal(false)
    setShowSavedEvents(false)
    setShowMyBookings(false)
    setAuthIntent(role)
  }

  const handleAuthenticated = (token: string, role: string) => {
    setAuthToken(token)
    setAuthIntent(null)

    if (role === 'organizer' || role === 'admin') {
      setSelectedEvent(null)
      setShowSavedEvents(false)
      setShowMyBookings(false)
      setShowOrganizerPortal(true)
      return
    }

    setShowOrganizerPortal(false)
    setShowSavedEvents(false)
  }

  const handleSignedOut = () => {
    localStorage.removeItem('spotly_access_token')
    setAuthToken('')
    setShowMyBookings(false)
    setAuthIntent('customer')
  }
  useEffect(() => {
    try {
      localStorage.setItem('spotly_saved_events', JSON.stringify(savedEvents))
    } catch {
      // Saved events remain available for this session if storage is unavailable.
    }
  }, [savedEvents])

  const fetchEvents = async () => {
    try {
      const response = await axios.get<EventListResponse>(
        `${API_BASE_URL}/events`,
        {
          params: {
            limit: 100,
            offset: 0,
          },
          timeout: 10000,
        },
      )

      setEvents(response.data.items)
      setTotalEvents(response.data.total)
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
  }

  useEffect(() => {
    void fetchEvents()
  }, [])

  const refreshEvents = () => {
    setLoading(true)
    setError(null)
    void fetchEvents()
  }

  const cities = useMemo(
    () => ['All cities', ...Array.from(new Set(events.map((event) => event.city))).sort()],
    [events],
  )

  const filteredEvents = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    const location = locationQuery.trim().toLowerCase()

    return events.filter((event) => {
      const matchesSearch =
        !query ||
        event.title.toLowerCase().includes(query) ||
        event.description.toLowerCase().includes(query) ||
        event.venue.toLowerCase().includes(query) ||
        event.city.toLowerCase().includes(query)

      const matchesLocation =
        !location ||
        event.city.toLowerCase().includes(location) ||
        event.venue.toLowerCase().includes(location)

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

  const scrollToEvents = () => {
    document.getElementById('home-events')?.scrollIntoView({ behavior: 'smooth' })
  }

  const clearFilters = () => {
    setSearchQuery('')
    setLocationQuery('')
    setSelectedCity('All cities')
  }

  return (
    <div className="min-h-screen bg-[#050505] text-[#F7F7F4]">
      <header className="spotly-site-header sticky top-0 z-50 border-b">
        <div className="mx-auto flex h-[76px] max-w-[1280px] items-center justify-between px-5 sm:px-8">
          <a
            href="#"
            onClick={(e) => {
              e.preventDefault()
              setSelectedEvent(null)
              setShowOrganizerPortal(false)
              setShowSavedEvents(false)
              setShowMyBookings(false)
              setAuthIntent(null)
            }}
            className="flex items-center gap-2.5"
            aria-label="Spotly home"
          >
            <SpotlyLogo size="md" />
          </a>

          <nav className="hidden items-center gap-8 md:flex">
            <a href="#home-events" className="spotly-nav-link spotly-nav-link-active">
              Discover
            </a>
            <a href="#cities" className="spotly-nav-link">
              Cities
            </a>
            <a href="#about" className="spotly-nav-link">
              About
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={scrollToEvents}
              className="spotly-header-btn hidden rounded-lg px-3.5 py-2 text-xs font-bold uppercase tracking-wider sm:block"
            >
              Explore
            </button>
            <button
              type="button"
              onClick={() => {
                setSelectedEvent(null)
                setShowOrganizerPortal(false)
                setShowMyBookings(false)
                setShowSavedEvents(true)
              }}
              aria-label={`View ${savedEventItems.length} saved events`}
              className="spotly-header-btn inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
            >
              <Heart size={15} />
              <span className="hidden sm:inline">Saved</span>
              {savedEventItems.length > 0 && (
                <span className="flex h-5 min-w-5 items-center justify-center rounded bg-[#D7FF00] px-1.5 text-[10px] font-extrabold text-[#050505]">
                  {savedEventItems.length}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                if (!authToken) {
                  requestAuth('customer')
                  return
                }
                setSelectedEvent(null)
                setShowOrganizerPortal(false)
                setShowSavedEvents(false)
                setShowMyBookings(true)
              }}
              className="spotly-header-btn inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-bold uppercase tracking-wider"
            >
              <Ticket size={15} />
              <span className="hidden sm:inline">My bookings</span>
            </button>

            <button
              type="button"
              onClick={() => requestAuth('organizer')}
              className="spotly-header-cta inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs"
            >
              Host <ArrowRight size={14} />
            </button>
          </div>
        </div>
      </header>

      {showOrganizerPortal ? (
        <OrganizerPortal
          apiBaseUrl={API_BASE_URL}
          onBack={() => setShowOrganizerPortal(false)}
        />
      ) : selectedEvent ? (
        <>
          <div className={authIntent ? 'hidden' : ''}>
            <EventDetails
              event={selectedEvent}
              onBack={() => setSelectedEvent(null)}
              authToken={authToken}
              onRequestAuth={() => requestAuth('customer')}
              onSignedOut={handleSignedOut}
            />
          </div>

          {authIntent && (
            <AuthPage
              apiBaseUrl={API_BASE_URL}
              initialRole={authIntent}
              onBack={() => setAuthIntent(null)}
              onAuthenticated={handleAuthenticated}
            />
          )}
        </>
      ) : authIntent ? (
        <AuthPage
          apiBaseUrl={API_BASE_URL}
          initialRole={authIntent}
          onBack={() => setAuthIntent(null)}
          onAuthenticated={handleAuthenticated}
        />
      ) : showSavedEvents ? (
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
                <span className="rounded bg-[#131313] border border-[rgba(247,247,244,0.16)] px-4 py-2 text-xs font-bold uppercase tracking-wider text-[#D7FF00]">
                  {savedEventItems.length} saved
                </span>

                <button
                  type="button"
                  onClick={() => {
                    setShowSavedEvents(false)
                    clearFilters()
                  }}
                  className="inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                >
                  Discover events <ArrowRight size={15} />
                </button>
              </div>
            </div>

            {loading ? (
              <div className="rounded-xl border border-[#e7edf6] bg-white px-6 py-20 text-center">
                <RefreshCw size={30} className="mx-auto animate-spin text-[#3979ec]" />
                <h2 className="mt-4 text-lg font-bold text-[#203b65]">
                  Loading your collection
                </h2>
                <p className="mt-2 text-sm text-[#8192a9]">
                  Finding your saved events...
                </p>
              </div>
            ) : error ? (
              <div className="rounded-xl border border-[#f1dada] bg-white px-6 py-16 text-center">
                <RefreshCw size={28} className="mx-auto text-[#d45b5b]" />
                <h2 className="mt-4 text-lg font-bold text-[#203b65]">
                  Couldn't load your saved events
                </h2>
                <p className="mt-2 text-sm text-[#8192a9]">
                  {error}
                </p>
                <button
                  type="button"
                  onClick={refreshEvents}
                  className="mt-5 rounded-lg bg-[#2864dc] px-5 py-3 text-sm font-semibold text-white hover:bg-[#1f55c2]"
                >
                  Try again
                </button>
              </div>
            ) : savedEventItems.length > 0 ? (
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
                          onError={(e) => {
                            e.currentTarget.onerror = null
                            e.currentTarget.src =
                              "https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1000&auto=format&fit=crop&q=85"
                          }}
                        />

                        <div className="absolute inset-0 bg-gradient-to-t from-[#193b70]/45 to-transparent pointer-events-none" />

                        <span className="event-category">EVENT</span>

                        <button
                          type="button"
                          onClick={() => toggleSaved(event.id)}
                          aria-label="Remove from saved events"
                          aria-pressed="true"
                          className="save-button save-button-active"
                        >
                          <Heart size={18} fill="currentColor" />
                        </button>

                        <div className="event-date-badge">
                          <strong>{dateParts.day}</strong>
                          <span>{dateParts.month}</span>
                        </div>
                      </div>

                      <div className="p-5">
                        <div className="flex items-center gap-2 text-xs font-semibold text-[#7990ae]">
                          <CalendarDays size={14} className="text-[#4380e8]" />
                          {formatEventDate(event.starts_at)}
                        </div>

                        <h2 className="mt-3 text-xl font-bold tracking-tight text-[#203b65] transition group-hover:text-[#3979ec]">
                          {event.title}
                        </h2>

                        <div className="mt-3 space-y-2 text-sm text-[#8091a8]">
                          <div className="flex items-start gap-2">
                            <MapPin size={15} className="mt-0.5 shrink-0 text-[#4380e8]" />
                            <span>{event.venue}, {event.city}</span>
                          </div>

                          <div className="flex items-center gap-2">
                            <Clock3 size={15} className="shrink-0 text-[#4380e8]" />
                            <span>{formatEventTime(event.starts_at)} IST</span>
                          </div>
                        </div>

                        <div className="mt-5 flex items-center justify-between border-t border-[#edf1f6] pt-4">
                          <div>
                            <span className="text-[11px] font-medium text-[#92a0b2]">
                              {startingPrice === null ? 'Ticket status' : 'Starting from'}
                            </span>
                            <p className="mt-0.5 text-lg font-extrabold text-[#203b65]">
                              {startingPrice === null ? 'Sold out' : formatPrice(startingPrice)}
                            </p>
                          </div>

                          <button
                            type="button"
                            onClick={() => setSelectedEvent(event)}
                            className="inline-flex items-center gap-2 rounded-lg bg-[#edf4ff] px-4 py-2.5 text-xs font-bold text-[#3473df] transition hover:bg-[#dceaff]"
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
              <div className="rounded-xl border border-dashed border-[#cfdbec] bg-white px-6 py-20 text-center">
                <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-[#edf4ff] text-[#3973d9]">
                  <Heart size={28} />
                </div>

                <h2 className="mt-5 text-xl font-bold text-[#203b65]">
                  Your collection is waiting
                </h2>

                <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[#8192a9]">
                  You haven't saved any events yet. Explore Spotly and tap the heart on an event you love.
                </p>

                <button
                  type="button"
                  onClick={() => {
                    setShowSavedEvents(false)
                    clearFilters()
                  }}
                  className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#2864DC] px-5 py-3 text-sm font-bold text-white transition hover:bg-[#1E51B8]"
                >
                  Explore events <ArrowRight size={16} />
                </button>
              </div>
            )}
          </section>
        </main>
      ) : showMyBookings ? (
        <MyBookings
          apiBaseUrl={API_BASE_URL}
          token={authToken}
          onBack={() => setShowMyBookings(false)}
          onSignedOut={handleSignedOut}
        />
      ) : (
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
          onOpenEvent={(event) => setSelectedEvent(event)}
          onClearFilters={clearFilters}
          onRefresh={refreshEvents}
          onHostEvent={() => requestAuth('organizer')}
        />
      )}

      <footer id="about" className="border-t border-[rgba(247,247,244,0.12)] bg-[#050505]">
        <div className="mx-auto grid max-w-[1280px] gap-10 px-5 py-12 sm:px-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <a href="#" className="inline-flex items-center gap-2.5" aria-label="Spotly home">
              <SpotlyLogo size="sm" />
            </a>
            <p className="mt-4 max-w-sm text-sm leading-6 text-[#A3A3A0]">
              Sonic Editorial event discovery and atomic ticket reservations across India.
            </p>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#D7FF00]">
              Platform
            </p>
            <ul className="mt-3 space-y-2 text-sm text-[#A3A3A0]">
              <li><a href="#home-events" className="hover:text-[#F7F7F4]">Explore events</a></li>
              <li><a href="#cities" className="hover:text-[#F7F7F4]">Cities</a></li>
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













