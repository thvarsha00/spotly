import { useMemo, useState } from 'react'
import { motion, MotionConfig } from 'motion/react'
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Compass,
  Dumbbell,
  Heart,
  Laptop,
  MapPin,
  Mic2,
  Music2,
  Palette,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Ticket,
  Utensils,
  X,
  Zap,
} from 'lucide-react'
import './HomePage.css'

export type HomeEvent = {
  id: string
  title: string
  city: string
  venue: string
  starts_at: string
  description: string
  category?: string
  ticket_tiers: {
    id: string
    name: string
    price_paise: number
    available_quantity: number
    is_available: boolean
  }[]
}

type HomePageProps = {
  events: HomeEvent[]
  filteredEvents: HomeEvent[]
  cities: string[]
  totalEvents: number
  loading: boolean
  error: string | null
  searchQuery: string
  locationQuery: string
  selectedCity: string
  savedEventIds: string[]
  onSearchChange: (value: string) => void
  onLocationChange: (value: string) => void
  onCityChange: (value: string) => void
  onToggleSaved: (eventId: string) => void
  onOpenEvent: (event: HomeEvent) => void
  onClearFilters: () => void
  onRefresh: () => void
  onHostEvent: () => void
}

type SortOption = 'date_asc' | 'price_asc' | 'price_desc'

const imageForEvent = (event: HomeEvent) => {
  const title = event.title.toLowerCase()

  if (title.includes('music')) {
    return 'https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=1200&auto=format&fit=crop&q=85'
  }

  if (title.includes('tech')) {
    return 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=1200&auto=format&fit=crop&q=85'
  }

  if (title.includes('comedy')) {
    return 'https://images.unsplash.com/photo-1585699324551-f6c309eedeca?w=1200&auto=format&fit=crop&q=85'
  }

  if (title.includes('canvas') || title.includes('art')) {
    return 'https://images.unsplash.com/photo-1577083552431-6e5fd01aa342?w=1200&auto=format&fit=crop&q=85'
  }

  return 'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1200&auto=format&fit=crop&q=85'
}

const formatPrice = (paise: number) =>
  `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`

const startingPrice = (event: HomeEvent): number | null => {
  const available = event.ticket_tiers.filter(
    (tier) => tier.is_available && tier.available_quantity > 0,
  )

  return available.length
    ? Math.min(...available.map((tier) => tier.price_paise))
    : null
}

const formatDate = (date: string) =>
  new Intl.DateTimeFormat('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(date))

const formatTime = (date: string) =>
  new Intl.DateTimeFormat('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: 'Asia/Kolkata',
  }).format(new Date(date))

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

const getEventCategory = (event: HomeEvent): string => {
  if (event.category) return event.category
  const text = `${event.title} ${event.description}`.toLowerCase()
  if (text.includes('music') || text.includes('concert') || text.includes('fest')) return 'Music & Concerts'
  if (text.includes('tech') || text.includes('summit') || text.includes('developer')) return 'Technology & Conferences'
  if (text.includes('comedy') || text.includes('laugh') || text.includes('stand-up')) return 'Comedy & Entertainment'
  if (text.includes('canvas') || text.includes('art') || text.includes('design')) return 'Arts & Creativity'
  return 'Lifestyle & Culture'
}

const genreDefinitions = [
  {
    name: 'Music & Concerts',
    description: 'Live sets, festivals & sonic nights',
    icon: Music2,
  },
  {
    name: 'Comedy & Entertainment',
    description: 'Stand-up, rooms & late-night laughs',
    icon: Mic2,
  },
  {
    name: 'Technology & Conferences',
    description: 'Summits, builders & future tech',
    icon: Laptop,
  },
  {
    name: 'Arts & Creativity',
    description: 'Exhibitions, galleries & creative spaces',
    icon: Palette,
  },
  {
    name: 'Food & Drink',
    description: 'Culinary trails, tastings & pop-ups',
    icon: Utensils,
  },
  {
    name: 'Sports & Fitness',
    description: 'Runs, tournaments & active mornings',
    icon: Dumbbell,
  },
  {
    name: 'Lifestyle & Culture',
    description: 'Markets, heritage walks & pop-ups',
    icon: Compass,
  },
]

export default function HomePage({
  events,
  filteredEvents,
  cities,
  totalEvents,
  loading,
  error,
  searchQuery,
  locationQuery,
  selectedCity,
  savedEventIds,
  onSearchChange,
  onLocationChange,
  onCityChange,
  onToggleSaved,
  onOpenEvent,
  onClearFilters,
  onRefresh,
  onHostEvent,
}: HomePageProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>('All')
  const [sortBy, setSortBy] = useState<SortOption>('date_asc')

  // Pick the first real event as the hero spotlight
  const heroEvent = useMemo(() => {
    if (events.length === 0) return null
    return events[0]
  }, [events])

  // Apply category filter + sort on top of App's filteredEvents
  const displayedEvents = useMemo(() => {
    let list = filteredEvents

    if (selectedCategory !== 'All') {
      list = list.filter((ev) => getEventCategory(ev) === selectedCategory)
    }

    const sorted = [...list]
    if (sortBy === 'date_asc') {
      sorted.sort(
        (a, b) =>
          new Date(a.starts_at).getTime() - new Date(b.starts_at).getTime(),
      )
    } else if (sortBy === 'price_asc') {
      sorted.sort((a, b) => {
        const pa = startingPrice(a) ?? Number.MAX_SAFE_INTEGER
        const pb = startingPrice(b) ?? Number.MAX_SAFE_INTEGER
        return pa - pb
      })
    } else if (sortBy === 'price_desc') {
      sorted.sort((a, b) => {
        const pa = startingPrice(a) ?? -1
        const pb = startingPrice(b) ?? -1
        return pb - pa
      })
    }

    return sorted
  }, [filteredEvents, selectedCategory, sortBy])

  const hasActiveFilters =
    Boolean(searchQuery.trim()) ||
    Boolean(locationQuery.trim()) ||
    selectedCity !== 'All cities' ||
    selectedCategory !== 'All'

  const handleClearAll = () => {
    setSelectedCategory('All')
    setSortBy('date_asc')
    onClearFilters()
  }

  const cityCounts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const ev of events) {
      counts.set(ev.city, (counts.get(ev.city) ?? 0) + 1)
    }
    return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [events])

  const scrollToExplore = () => {
    document.getElementById('home-events')?.scrollIntoView({ behavior: 'smooth' })
  }

  return (
    <MotionConfig reducedMotion="user">
      <main className="min-h-screen bg-[#050505] text-[#F7F7F4]">
        {/* ============================================================
            1. CINEMATIC EDITORIAL HERO
            ============================================================ */}
        <section className="sonic-hero-grid relative overflow-hidden border-b border-[rgba(247,247,244,0.12)]">
          <div className="mx-auto max-w-[1280px] px-5 pb-14 pt-10 sm:px-8 sm:pb-20 sm:pt-14">
            <div className="grid items-center gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:gap-12">
              {/* Left: Oversized Editorial Headline & Search */}
              <motion.div
                initial={{ opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45 }}
              >
                <div className="inline-flex items-center gap-2 rounded border border-[rgba(215,255,0,0.4)] bg-[#131313] px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.2em] text-[#D7FF00]">
                  <Sparkles size={13} />
                  LIVE CULTURE &amp; TICKETING
                </div>

                <h1
                  className="mt-5 font-editorial uppercase tracking-[0.015em] text-[#F7F7F4]"
                  style={{ fontSize: 'clamp(4rem, 9vw, 7.5rem)', lineHeight: 0.88 }}
                >
                  FEEL THE{' '}
                  <span className="text-[#D7FF00]">MOMENT.</span>
                </h1>

                <p className="mt-5 max-w-xl text-base leading-7 text-[#A3A3A0] sm:text-lg">
                  Curated concerts, tech summits, comedy rooms, and cultural
                  gatherings across India. Instant atomic holds and verified
                  entry.
                </p>

                {/* Elegant Event Search Panel */}
                <div className="sonic-search-panel mt-8 p-3 sm:p-4">
                  <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
                    <label className="relative block">
                      <span className="sr-only">Search events</span>
                      <Search
                        size={16}
                        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#A3A3A0]"
                      />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => onSearchChange(e.target.value)}
                        placeholder="Search artists, events, venues..."
                        className="sonic-input w-full py-3 pl-10 pr-4 text-sm"
                      />
                    </label>

                    <label className="relative block">
                      <span className="sr-only">Filter by city or venue</span>
                      <MapPin
                        size={16}
                        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#A3A3A0]"
                      />
                      <input
                        type="text"
                        value={locationQuery}
                        onChange={(e) => onLocationChange(e.target.value)}
                        placeholder="City or venue..."
                        className="sonic-input w-full py-3 pl-10 pr-4 text-sm"
                      />
                    </label>

                    <button
                      type="button"
                      onClick={scrollToExplore}
                      className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#D7FF00] px-6 py-3 text-sm font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                    >
                      Explore <ArrowRight size={16} />
                    </button>
                  </div>
                </div>

                {/* Live Stats Strip */}
                <div className="mt-6 flex flex-wrap items-center gap-6 text-xs font-semibold uppercase tracking-[0.14em] text-[#A3A3A0]">
                  <span>
                    <strong className="text-[#F7F7F4]">{totalEvents}</strong>{' '}
                    Published Events
                  </span>
                  <span className="h-1 w-1 rounded-full bg-[#751BFF]" />
                  <span>
                    <strong className="text-[#F7F7F4]">
                      {Math.max(0, cities.length - 1)}
                    </strong>{' '}
                    Cities
                  </span>
                  <span className="h-1 w-1 rounded-full bg-[#F000A8]" />
                  <span>Atomic 5-Min Holds</span>
                </div>
              </motion.div>

              {/* Right: Hero Featured Event Card */}
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.1 }}
              >
                {heroEvent ? (
                  <div
                    onClick={() => onOpenEvent(heroEvent)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        onOpenEvent(heroEvent)
                      }
                    }}
                    className="group relative cursor-pointer overflow-hidden rounded-xl border border-[rgba(247,247,244,0.16)] bg-[#131313] transition hover:border-[#D7FF00]"
                  >
                    <div className="relative h-[340px] sm:h-[420px]">
                      <img
                        src={imageForEvent(heroEvent)}
                        alt={heroEvent.title}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-[#050505] via-[#050505]/45 to-transparent" />

                      <div className="absolute left-5 top-5 flex items-center gap-2">
                        <span className="rounded bg-[#D7FF00] px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-[0.16em] text-[#050505]">
                          FEATURED
                        </span>
                        <span className="rounded border border-[rgba(247,247,244,0.25)] bg-[#050505]/80 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-[#F7F7F4]">
                          {heroEvent.city}
                        </span>
                      </div>

                      <div className="absolute bottom-5 left-5 right-5">
                        <p className="text-xs font-semibold uppercase tracking-[0.15em] text-[#D7FF00]">
                          {formatDate(heroEvent.starts_at)} ·{' '}
                          {formatTime(heroEvent.starts_at)} IST
                        </p>
                        <h2 className="mt-1.5 font-editorial text-4xl uppercase tracking-wide text-[#F7F7F4] sm:text-5xl">
                          {heroEvent.title}
                        </h2>
                        <div className="mt-3 flex items-center justify-between border-t border-[rgba(247,247,244,0.14)] pt-3">
                          <span className="text-xs text-[#A3A3A0]">
                            {heroEvent.venue}
                          </span>
                          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#D7FF00]">
                            {startingPrice(heroEvent) !== null
                              ? `From ${formatPrice(startingPrice(heroEvent)!)}`
                              : 'Sold out'}{' '}
                            <ArrowRight size={14} />
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex h-[340px] items-center justify-center rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-8 text-center">
                    <p className="text-sm text-[#A3A3A0]">
                      {loading
                        ? 'Loading featured event...'
                        : 'Featured events will appear here.'}
                    </p>
                  </div>
                )}
              </motion.div>
            </div>
          </div>
        </section>

        {/* ============================================================
            2. DISCOVER BY CATEGORY
            ============================================================ */}
        <section className="border-b border-[rgba(247,247,244,0.1)] bg-[#131313] py-14">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8">
            <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="section-eyebrow">CURATED VERTICALS</p>
                <h2 className="section-title mt-2">DISCOVER BY CATEGORY</h2>
              </div>
              {selectedCategory !== 'All' && (
                <button
                  type="button"
                  onClick={() => setSelectedCategory('All')}
                  className="inline-flex items-center gap-1.5 rounded border border-[rgba(247,247,244,0.2)] px-3 py-1.5 text-xs font-semibold uppercase tracking-wider text-[#F7F7F4] hover:border-[#D7FF00] hover:text-[#D7FF00]"
                >
                  <X size={13} /> Clear category
                </button>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {genreDefinitions.map((genre) => {
                const Icon = genre.icon
                const isActive = selectedCategory === genre.name
                const matchCount = events.filter(
                  (ev) => getEventCategory(ev) === genre.name,
                ).length

                return (
                  <button
                    key={genre.name}
                    type="button"
                    onClick={() => {
                      setSelectedCategory(isActive ? 'All' : genre.name)
                      scrollToExplore()
                    }}
                    className={`group flex flex-col justify-between rounded-xl border p-5 text-left transition ${
                      isActive
                        ? 'border-[#D7FF00] bg-[#1C1B1B]'
                        : 'border-[rgba(247,247,244,0.12)] bg-[#050505] hover:border-[rgba(215,255,0,0.45)] hover:bg-[#1C1B1B]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`flex h-10 w-10 items-center justify-center rounded-lg ${
                          isActive
                            ? 'bg-[#D7FF00] text-[#050505]'
                            : 'bg-[#1C1B1B] text-[#D7FF00]'
                        }`}
                      >
                        <Icon size={20} />
                      </span>
                      <span className="text-xs font-bold uppercase tracking-wider text-[#A3A3A0]">
                        {matchCount} {matchCount === 1 ? 'event' : 'events'}
                      </span>
                    </div>
                    <div className="mt-5">
                      <h3 className="font-editorial text-2xl tracking-wide text-[#F7F7F4]">
                        {genre.name}
                      </h3>
                      <p className="mt-1 text-xs text-[#A3A3A0]">
                        {genre.description}
                      </p>
                    </div>
                  </button>
                )
              })}
            </div>
          </div>
        </section>

        {/* ============================================================
            3. EXPLORE EVENTS GRID (FILTERS, SORT, CARDS)
            ============================================================ */}
        <section id="home-events" className="py-16 sm:py-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8">
            <div className="mb-8 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <p className="section-eyebrow">UPCOMING LINEUP</p>
                <h2 className="section-title mt-2">EXPLORE EVENTS</h2>
              </div>

              {/* City Pills & Sort */}
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex flex-wrap gap-2">
                  {cities.map((city) => {
                    const active = selectedCity === city
                    return (
                      <button
                        key={city}
                        type="button"
                        onClick={() => onCityChange(city)}
                        className={`rounded-md px-3.5 py-2 text-xs font-semibold uppercase tracking-wider ${
                          active ? 'sonic-pill-active' : 'sonic-pill'
                        }`}
                      >
                        {city}
                      </button>
                    )
                  })}
                </div>

                <label className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#A3A3A0]">
                  <span>Sort</span>
                  <select
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value as SortOption)}
                    className="sonic-input px-3 py-2 text-xs font-semibold text-[#F7F7F4]"
                  >
                    <option value="date_asc">Earliest first</option>
                    <option value="price_asc">Price: Low to High</option>
                    <option value="price_desc">Price: High to Low</option>
                  </select>
                </label>

                {hasActiveFilters && (
                  <button
                    type="button"
                    onClick={handleClearAll}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[rgba(247,247,244,0.2)] px-3 py-2 text-xs font-semibold uppercase tracking-wider text-[#F7F7F4] hover:border-[#D7FF00] hover:text-[#D7FF00]"
                  >
                    <X size={13} /> Reset
                  </button>
                )}
              </div>
            </div>

            {loading ? (
              <div className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] px-6 py-20 text-center">
                <RefreshCw
                  size={30}
                  className="mx-auto animate-spin text-[#D7FF00]"
                />
                <h3 className="mt-4 font-editorial text-3xl text-[#F7F7F4]">
                  LOADING LINEUP
                </h3>
                <p className="mt-2 text-sm text-[#A3A3A0]">
                  Fetching live published events and ticket availability...
                </p>
              </div>
            ) : error ? (
              <div className="rounded-xl border border-[#F000A8]/40 bg-[#131313] px-6 py-16 text-center">
                <RefreshCw size={28} className="mx-auto text-[#F000A8]" />
                <h3 className="mt-4 font-editorial text-3xl text-[#F7F7F4]">
                  UNABLE TO LOAD EVENTS
                </h3>
                <p className="mt-2 text-sm text-[#A3A3A0]">{error}</p>
                <button
                  type="button"
                  onClick={onRefresh}
                  className="mt-6 rounded-lg bg-[#D7FF00] px-5 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] hover:bg-[#E4FF4D]"
                >
                  Try again
                </button>
              </div>
            ) : displayedEvents.length > 0 ? (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {displayedEvents.map((event) => {
                  const dateParts = getDateParts(event.starts_at)
                  const price = startingPrice(event)
                  const isSaved = savedEventIds.includes(event.id)

                  return (
                    <article key={event.id} className="event-card group">
                      <div className="event-image-wrap">
                        <img
                          src={imageForEvent(event)}
                          alt={event.title}
                          className="event-image"
                          loading="lazy"
                          onError={(e) => {
                            e.currentTarget.onerror = null
                            e.currentTarget.src =
                              'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=1000&auto=format&fit=crop&q=85'
                          }}
                        />
                        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#050505]/85 via-transparent to-transparent" />

                        <span className="event-category">
                          {getEventCategory(event)}
                        </span>

                        <button
                          type="button"
                          onClick={() => onToggleSaved(event.id)}
                          aria-label={
                            isSaved
                              ? 'Remove from saved events'
                              : 'Save event'
                          }
                          aria-pressed={isSaved}
                          className={`save-button ${
                            isSaved ? 'save-button-active' : ''
                          }`}
                        >
                          <Heart
                            size={16}
                            fill={isSaved ? 'currentColor' : 'none'}
                          />
                        </button>

                        <div className="event-date-badge">
                          <strong>{dateParts.day}</strong>
                          <span>{dateParts.month}</span>
                        </div>
                      </div>

                      <div className="flex flex-1 flex-col justify-between p-5">
                        <div>
                          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#D7FF00]">
                            <CalendarDays size={13} />
                            {formatDate(event.starts_at)} ·{' '}
                            {formatTime(event.starts_at)} IST
                          </div>

                          <h3 className="mt-2.5 font-editorial text-3xl tracking-wide text-[#F7F7F4] transition group-hover:text-[#D7FF00]">
                            {event.title}
                          </h3>

                          <p className="mt-2 flex items-start gap-2 text-sm text-[#A3A3A0]">
                            <MapPin
                              size={15}
                              className="mt-0.5 shrink-0 text-[#A3A3A0]"
                            />
                            <span>
                              {event.venue}, {event.city}
                            </span>
                          </p>
                        </div>

                        <div className="mt-5 flex items-center justify-between border-t border-[rgba(247,247,244,0.1)] pt-4">
                          <div>
                            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#A3A3A0]">
                              {price === null ? 'Status' : 'From'}
                            </span>
                            <p className="mt-0.5 text-lg font-extrabold text-[#F7F7F4]">
                              {price === null ? 'Sold out' : formatPrice(price)}
                            </p>
                          </div>

                          <button
                            type="button"
                            onClick={() => onOpenEvent(event)}
                            className="inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
                          >
                            Get tickets <ArrowRight size={14} />
                          </button>
                        </div>
                      </div>
                    </article>
                  )
                })}
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-[rgba(247,247,244,0.2)] bg-[#131313] px-6 py-20 text-center">
                <Ticket size={32} className="mx-auto text-[#D7FF00]" />
                <h3 className="mt-4 font-editorial text-3xl text-[#F7F7F4]">
                  NO MATCHING EVENTS
                </h3>
                <p className="mx-auto mt-2 max-w-md text-sm text-[#A3A3A0]">
                  No published events match your current search or city filter.
                </p>
                {hasActiveFilters && (
                  <button
                    type="button"
                    onClick={handleClearAll}
                    className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#D7FF00] px-5 py-2.5 text-xs font-bold uppercase tracking-wider text-[#050505] hover:bg-[#E4FF4D]"
                  >
                    Clear all filters
                  </button>
                )}
              </div>
            )}
          </div>
        </section>

        {/* ============================================================
            4. EXPLORE BY CITY
            ============================================================ */}
        <section
          id="cities"
          className="border-t border-[rgba(247,247,244,0.1)] bg-[#131313] py-16"
        >
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8">
            <p className="section-eyebrow">ACROSS INDIA</p>
            <h2 className="section-title mt-2">EXPLORE BY CITY</h2>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {cityCounts.map(([city, count]) => (
                <button
                  key={city}
                  type="button"
                  onClick={() => {
                    onCityChange(city)
                    scrollToExplore()
                  }}
                  className="group flex items-center justify-between rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#050505] p-5 text-left transition hover:border-[#D7FF00] hover:bg-[#1C1B1B]"
                >
                  <div>
                    <h3 className="font-editorial text-3xl tracking-wide text-[#F7F7F4] group-hover:text-[#D7FF00]">
                      {city}
                    </h3>
                    <p className="mt-1 text-xs font-semibold uppercase tracking-wider text-[#A3A3A0]">
                      {count} {count === 1 ? 'event' : 'events'}
                    </p>
                  </div>
                  <ArrowRight
                    size={18}
                    className="text-[#A3A3A0] transition group-hover:translate-x-1 group-hover:text-[#D7FF00]"
                  />
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* ============================================================
            5. WHY SPOTLY & HOW IT WORKS
            ============================================================ */}
        <section className="border-t border-[rgba(247,247,244,0.1)] py-16 sm:py-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8">
            <div className="grid gap-12 lg:grid-cols-2">
              {/* Why Spotly */}
              <div>
                <p className="section-eyebrow">BUILT FOR RELIABILITY</p>
                <h2 className="section-title mt-2">WHY SPOTLY</h2>
                <div className="mt-8 space-y-4">
                  <div className="flex gap-4 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#D7FF00] text-[#050505]">
                      <Zap size={20} />
                    </span>
                    <div>
                      <h3 className="font-editorial text-2xl text-[#F7F7F4]">
                        ATOMIC INVENTORY HOLDS
                      </h3>
                      <p className="mt-1 text-sm text-[#A3A3A0]">
                        Your selected tickets are locked in PostgreSQL for 5
                        minutes while you complete checkout—zero overselling.
                      </p>
                    </div>
                  </div>

                  <div className="flex gap-4 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#751BFF] text-[#F7F7F4]">
                      <ShieldCheck size={20} />
                    </span>
                    <div>
                      <h3 className="font-editorial text-2xl text-[#F7F7F4]">
                        IDEMPOTENT CHECKOUT
                      </h3>
                      <p className="mt-1 text-sm text-[#A3A3A0]">
                        Network hiccups never create duplicate charges or
                        duplicate bookings.
                      </p>
                    </div>
                  </div>
                </div>
              </div>

              {/* How It Works */}
              <div>
                <p className="section-eyebrow">THREE STEPS</p>
                <h2 className="section-title mt-2">HOW IT WORKS</h2>
                <div className="mt-8 space-y-4">
                  {[
                    {
                      step: '01',
                      title: 'DISCOVER & SELECT',
                      desc: 'Browse published events by city or category and pick your ticket tier.',
                      icon: Clock3,
                    },
                    {
                      step: '02',
                      title: 'HOLD YOUR SEATS',
                      desc: 'Lock up to 10 tickets with a live 5-minute countdown timer.',
                      icon: Ticket,
                    },
                    {
                      step: '03',
                      title: 'CONFIRM & ATTEND',
                      desc: 'Complete verification and access your booking reference anytime.',
                      icon: CheckCircle2,
                    },
                  ].map((item) => {
                    const StepIcon = item.icon
                    return (
                      <div
                        key={item.step}
                        className="flex items-start gap-4 rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5"
                      >
                        <span className="font-editorial text-3xl text-[#D7FF00]">
                          {item.step}
                        </span>
                        <div className="flex-1">
                          <h3 className="font-editorial text-2xl text-[#F7F7F4]">
                            {item.title}
                          </h3>
                          <p className="mt-1 text-sm text-[#A3A3A0]">
                            {item.desc}
                          </p>
                        </div>
                        <StepIcon
                          size={20}
                          className="mt-1 shrink-0 text-[#A3A3A0]"
                        />
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ============================================================
            6. ORGANIZER CALL TO ACTION
            ============================================================ */}
        <section className="border-t border-[rgba(247,247,244,0.1)] bg-[#131313] py-16">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8">
            <div className="flex flex-col items-start justify-between gap-8 rounded-2xl border border-[rgba(215,255,0,0.35)] bg-[#050505] p-8 sm:p-12 lg:flex-row lg:items-center">
              <div>
                <p className="section-eyebrow">FOR CREATORS &amp; ORGANIZERS</p>
                <h2 className="section-title mt-2">
                  HOST YOUR NEXT EVENT ON{' '}
                  <span className="text-[#D7FF00]">SPOTLY</span>
                </h2>
                <p className="mt-3 max-w-xl text-sm leading-6 text-[#A3A3A0]">
                  Launch ticketed experiences with real-time tier capacity,
                  draft/published controls, and reliable checkout.
                </p>
              </div>
              <button
                type="button"
                onClick={onHostEvent}
                className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-[#D7FF00] px-6 py-3.5 text-sm font-bold uppercase tracking-wider text-[#050505] transition hover:bg-[#E4FF4D]"
              >
                Open Organizer Portal <ArrowRight size={16} />
              </button>
            </div>
          </div>
        </section>
      </main>
    </MotionConfig>
  )
}
