
import { useMemo, useState } from 'react'
import { motion, MotionConfig, useReducedMotion } from 'motion/react'
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Compass,
  Heart,
  MapPin,
  RefreshCw,
  Search,
  Ticket,
  Users,
  X,
  Music2,
  Palette,
  Mic2,
  Laptop,
  Sparkles,
} from 'lucide-react'
import './HomePage.css'

export type HomeEvent = {
  id: string
  title: string
  city: string
  venue: string
  starts_at: string
  description: string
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

const genreDefinitions = [
  {
    name: 'Music',
    description: 'Live music and performances',
    icon: Music2,
    keywords: ['music', 'concert', 'live', 'band', 'dj'],
  },
  {
    name: 'Technology',
    description: 'Ideas, innovation and tech',
    icon: Laptop,
    keywords: ['tech', 'technology', 'developer', 'ai', 'startup'],
  },
  {
    name: 'Comedy',
    description: 'Laughs and good company',
    icon: Mic2,
    keywords: ['comedy', 'standup', 'stand-up', 'humour', 'humor'],
  },
  {
    name: 'Arts & Creativity',
    description: 'Art, design and expression',
    icon: Palette,
    keywords: ['art', 'canvas', 'creative', 'design', 'paint'],
  },
]

function EventCard({
  event,
  index,
  saved,
  onToggleSaved,
  onOpenEvent,
}: {
  event: HomeEvent
  index: number
  saved: boolean
  onToggleSaved: () => void
  onOpenEvent: () => void
}) {
  const price = startingPrice(event)

  return (
    <motion.article
      className={`home-event-card home-event-card-${index % 3}`}
      initial={{ opacity: 0, y: 20 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.15 }}
      transition={{ duration: 0.45, delay: (index % 3) * 0.06 }}
    >
      <div className="home-event-image">
        <img src={imageForEvent(event)} alt={event.title} loading="lazy" />

        <button
          type="button"
          className={`home-save-button ${saved ? 'is-saved' : ''}`}
          onClick={onToggleSaved}
          aria-label={saved ? 'Remove from saved events' : 'Save event'}
          aria-pressed={saved}
        >
          <Heart size={18} fill={saved ? 'currentColor' : 'none'} />
        </button>
      </div>

      <div className="home-event-content">
        <div className="home-event-meta">
          <span><CalendarDays size={14} /> {formatDate(event.starts_at)}</span>
          <span><MapPin size={14} /> {event.city}</span>
        </div>

        <h3>{event.title}</h3>
        <p className="home-event-venue">{event.venue}</p>

        <div className="home-event-bottom">
          <div>
            <small>{price === null ? 'Ticket status' : 'Tickets from'}</small>
            <strong>{price === null ? 'Sold out' : formatPrice(price)}</strong>
          </div>

          <button type="button" onClick={onOpenEvent}>
            Explore <ArrowRight size={16} />
          </button>
        </div>
      </div>
    </motion.article>
  )
}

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
  const prefersReducedMotion = useReducedMotion()

  const [sortOrder, setSortOrder] = useState<
    'soonest' | 'price-low' | 'price-high'
  >('soonest')

  const featuredEvent = useMemo(() => {
    const upcoming = events
      .filter((event) => new Date(event.starts_at).getTime() >= Date.now())
      .sort(
        (a, b) =>
          new Date(a.starts_at).getTime() -
          new Date(b.starts_at).getTime(),
      )

    return upcoming[0] ?? null
  }, [events])

  const sortedEvents = useMemo(() => {
    const result = [...filteredEvents]

    if (sortOrder === 'price-low') {
      result.sort(
        (a, b) =>
          (startingPrice(a) ?? Infinity) -
          (startingPrice(b) ?? Infinity),
      )
    } else if (sortOrder === 'price-high') {
      result.sort(
        (a, b) =>
          (startingPrice(b) ?? -1) -
          (startingPrice(a) ?? -1),
      )
    } else {
      result.sort(
        (a, b) =>
          new Date(a.starts_at).getTime() -
          new Date(b.starts_at).getTime(),
      )
    }

    return result
  }, [filteredEvents, sortOrder])

  const availableGenres = useMemo(() => {
    const searchableEvents = events

    return genreDefinitions
      .map((genre) => ({
        ...genre,
        count: searchableEvents.filter((event) => {
          const content = `${event.title} ${event.description}`.toLowerCase()
          return genre.keywords.some((keyword) => content.includes(keyword))
        }).length,
      }))
      .filter((genre) => genre.count > 0)
  }, [events])

  const motionTransition = prefersReducedMotion
    ? { duration: 0 }
    : { duration: 0.6, ease: 'easeOut' as const }

  const scrollToEvents = () => {
    document.getElementById('home-events')?.scrollIntoView({
      behavior: prefersReducedMotion ? 'auto' : 'smooth',
    })
  }

  const chooseGenre = (genre: string) => {
    onSearchChange(genre)
    onCityChange('All cities')
    scrollToEvents()
  }

  return (
    <MotionConfig reducedMotion="user">
      <main className="home-page">

        {/* HERO */}
        <section className="home-hero">
          <div className="home-hero-orbit home-hero-orbit-one" />
          <div className="home-hero-orbit home-hero-orbit-two" />

          <div className="home-hero-inner">
            <motion.div
              className="home-hero-copy"
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={motionTransition}
            >
              <div className="home-kicker">
                <span className="home-kicker-dot" />
                DISCOVER SOMETHING DIFFERENT
              </div>

              <h1>
                Your next favourite
                <span> experience starts here.</span>
              </h1>

              <p>
                From live performances to fresh ideas and creative
                experiences, discover events worth stepping out for.
              </p>

              <div className="home-hero-actions">
                <button
                  type="button"
                  className="home-primary-button"
                  onClick={scrollToEvents}
                >
                  Explore events <ArrowRight size={18} />
                </button>
              </div>

              <div className="home-hero-stats">
                <div>
                  <strong>{loading ? '—' : totalEvents}</strong>
                  <span>Published events</span>
                </div>

                <i />

                <div>
                  <strong>{loading ? '—' : Math.max(0, cities.length - 1)}</strong>
                  <span>Cities to explore</span>
                </div>
              </div>
            </motion.div>

            <motion.div
              className="home-hero-feature"
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ ...motionTransition, delay: 0.1 }}
            >
              {featuredEvent ? (
                <button
                  type="button"
                  className="home-feature-image"
                  onClick={() => onOpenEvent(featuredEvent)}
                  aria-label={`Explore ${featuredEvent.title}`}
                >
                  <img
                    src={imageForEvent(featuredEvent)}
                    alt={featuredEvent.title}
                  />

                  <span className="home-feature-label">
                    UPCOMING ON SPOTLY
                  </span>

                  <span className="home-feature-overlay">
                    <small>
                      {featuredEvent.city} · {formatDate(featuredEvent.starts_at)}
                    </small>
                    <strong>{featuredEvent.title}</strong>
                    <span>
                      Explore event <ArrowRight size={16} />
                    </span>
                  </span>
                </button>
              ) : (
                <div className="home-feature-empty">
                  <Ticket size={42} />
                  <strong>Your next experience starts here.</strong>
                  <span>Published events will appear here.</span>
                </div>
              )}
            </motion.div>
          </div>
        </section>

        {/* SEARCH */}
        <section className="home-search-wrap" aria-label="Find events">
          <div className="home-search-panel">
            <label className="home-search-field">
              <Search size={19} />
              <span>
                <small>WHAT DO YOU WANT TO DO?</small>
                <input
                  value={searchQuery}
                  onChange={(event) => onSearchChange(event.target.value)}
                  placeholder="Music, comedy, creativity..."
                />
              </span>
            </label>

            <div className="home-search-divider" />

            <label className="home-search-field">
              <MapPin size={19} />
              <span>
                <small>CHOOSE YOUR CITY</small>
                <input
                  value={locationQuery}
                  onChange={(event) => onLocationChange(event.target.value)}
                  placeholder="City or venue"
                />
              </span>
            </label>

            <button
              type="button"
              onClick={scrollToEvents}
              className="home-search-button"
            >
              Find events <ArrowRight size={17} />
            </button>
          </div>
        </section>

        {/* GENRE DISCOVERY */}
        {availableGenres.length > 0 && (
          <section className="home-genre-section">
            <div className="home-section-heading">
              <div>
                <span className="home-section-kicker">FIND YOUR KIND OF FUN</span>
                <h2>Explore by interest.</h2>
                <p>Choose a category to discover matching published events.</p>
              </div>
            </div>

            <div className="home-genre-grid">
              {availableGenres.map((genre) => {
                const Icon = genre.icon

                return (
                  <button
                    type="button"
                    key={genre.name}
                    className="home-genre-card"
                    onClick={() => chooseGenre(genre.name)}
                  >
                    <span className="home-genre-icon">
                      <Icon size={25} />
                    </span>
                    <strong>{genre.name}</strong>
                    <small>{genre.count} matching {genre.count === 1 ? 'event' : 'events'}</small>
                    <ArrowRight size={18} />
                  </button>
                )
              })}
            </div>
          </section>
        )}

        {/* CITY DISCOVERY */}
        <section id="cities" className="home-discovery">
          <div className="home-section-heading">
            <div>
              <span className="home-section-kicker">A CHANGE OF SCENE</span>
              <h2>Where to next?</h2>
              <p>Pick a city and see what's happening there.</p>
            </div>
          </div>

          <div className="home-city-grid">
            {cities.map((city, index) => {
              const cityCount =
                city === 'All cities'
                  ? events.length
                  : events.filter((event) => event.city === city).length

              return (
                <motion.button
                  key={city}
                  type="button"
                  onClick={() => onCityChange(city)}
                  className={`home-city-tile ${selectedCity === city ? 'active' : ''}`}
                  whileHover={prefersReducedMotion ? undefined : { y: -4 }}
                  whileTap={prefersReducedMotion ? undefined : { scale: 0.98 }}
                  transition={{ duration: 0.2 }}
                >
                  <span className="home-city-index">
                    {String(index + 1).padStart(2, '0')}
                  </span>

                  <span className="home-city-copy">
                    <strong>{city === 'All cities' ? 'Everywhere' : city}</strong>
                    <small>
                      {cityCount} {cityCount === 1 ? 'event' : 'events'} to explore
                    </small>
                  </span>

                  <ArrowRight size={19} />
                </motion.button>
              )
            })}
          </div>
        </section>

        {/* EVENTS */}
        <section id="home-events" className="home-events-section">
          <div className="home-section-heading home-events-heading">
            <div>
              <span className="home-section-kicker">THE GOOD STUFF</span>
              <h2>Plans worth making.</h2>
              <p>Browse events currently published on Spotly.</p>
            </div>

            <div className="home-events-tools">
              <label className="home-sort-control">
                <span>Sort by</span>
                <select
                  value={sortOrder}
                  onChange={(event) =>
                    setSortOrder(
                      event.target.value as
                        | 'soonest'
                        | 'price-low'
                        | 'price-high',
                    )
                  }
                >
                  <option value="soonest">Soonest first</option>
                  <option value="price-low">Price: low to high</option>
                  <option value="price-high">Price: high to low</option>
                </select>
              </label>

              <div className="home-results-count">
                <strong>{filteredEvents.length.toString().padStart(2, '0')}</strong>
                <span>
                  {filteredEvents.length === 1 ? 'EVENT FOUND' : 'EVENTS FOUND'}
                </span>
              </div>
            </div>
          </div>

          {loading ? (
            <div className="home-state-panel">
              <RefreshCw className="home-spin" size={28} />
              <strong>Finding your next experience...</strong>
              <span>Loading published events.</span>
            </div>
          ) : error ? (
            <div className="home-state-panel home-state-error">
              <RefreshCw size={28} />
              <strong>We couldn't load events.</strong>
              <span>{error}</span>
              <button type="button" onClick={onRefresh}>Try again</button>
            </div>
          ) : events.length === 0 ? (
            <div className="home-state-panel">
              <Ticket size={30} />
              <strong>Nothing on the calendar just yet.</strong>
              <span>New events will appear here when organizers publish them.</span>
            </div>
          ) : filteredEvents.length > 0 ? (
            <div className="home-event-grid">
              {sortedEvents.map((event, index) => (
                <EventCard
                  key={event.id}
                  event={event}
                  index={index}
                  saved={savedEventIds.includes(event.id)}
                  onToggleSaved={() => onToggleSaved(event.id)}
                  onOpenEvent={() => onOpenEvent(event)}
                />
              ))}
            </div>
          ) : (
            <div className="home-state-panel">
              <Search size={30} />
              <strong>No plans found for that search.</strong>
              <span>Try a different keyword or city.</span>
              <button type="button" onClick={onClearFilters}>
                <X size={15} /> Clear filters
              </button>
            </div>
          )}
        </section>

        {/* TRENDING / ARTIST DISCOVERY */}
        <section className="home-artist-section">
          <div className="home-artist-copy">
            <span className="home-section-kicker">DISCOVER WHAT YOU LOVE</span>
            <h2>Find your next big thing.</h2>
            <p>
              Looking for a particular kind of experience? Start with a
              search and explore the events currently listed on Spotly.
            </p>
            <small>
              Artist-specific discovery will be available when event listings
              include artist information.
            </small>
          </div>

          <div className="home-artist-search-card">
            <div className="home-artist-search-icon">
              <Sparkles size={25} />
            </div>
            <strong>Let curiosity lead.</strong>
            <p>Explore live music, technology, comedy and creative experiences.</p>
            <button type="button" onClick={scrollToEvents}>
              Discover events <ArrowRight size={17} />
            </button>
          </div>
        </section>

        {/* WHY SPOTLY */}
        <section className="home-why-section">
          <div className="home-section-heading">
            <div>
              <span className="home-section-kicker">WHY SPOTLY</span>
              <h2>Less scrolling. More living.</h2>
              <p>A simple place to discover events and make plans.</p>
            </div>
          </div>

          <div className="home-why-grid">
            <article className="home-why-card">
              <span><Compass size={25} /></span>
              <h3>Discover with ease</h3>
              <p>Explore published events by interest, city and date.</p>
            </article>

            <article className="home-why-card">
              <span><Ticket size={25} /></span>
              <h3>Clear ticket details</h3>
              <p>See ticket options and current availability before booking.</p>
            </article>

            <article className="home-why-card">
              <span><Heart size={25} /></span>
              <h3>Save what you love</h3>
              <p>Keep interesting events close while you decide what to do.</p>
            </article>
          </div>
        </section>

        {/* HOW IT WORKS */}
        <section className="home-how-section">
          <div className="home-section-heading">
            <div>
              <span className="home-section-kicker">THREE SIMPLE STEPS</span>
              <h2>From discovery to done.</h2>
              <p>Your next plan is only a few steps away.</p>
            </div>
          </div>

          <div className="home-how-grid">
            <article className="home-how-card">
              <span className="home-how-number">01</span>
              <Search size={25} />
              <h3>Find your event</h3>
              <p>Search by keyword or explore events in your city.</p>
            </article>

            <article className="home-how-card">
              <span className="home-how-number">02</span>
              <CalendarDays size={25} />
              <h3>Choose your experience</h3>
              <p>Review the event details, date and available ticket options.</p>
            </article>

            <article className="home-how-card">
              <span className="home-how-number">03</span>
              <CheckCircle2 size={25} />
              <h3>Confirm your booking</h3>
              <p>Complete the booking flow and keep your confirmation handy.</p>
            </article>
          </div>
        </section>

        {/* ORGANIZER CTA */}
        <section className="home-host-section">
          <div className="home-host-art" aria-hidden="true">
            <Users size={100} />
          </div>

          <div className="home-host-copy">
            <span>FOR EVENT ORGANIZERS</span>
            <h2>Have something<br />worth bringing people together for?</h2>
            <p>
              Create an event, share your idea and bring your community
              together with Spotly.
            </p>
            <button type="button" onClick={onHostEvent}>
              Become an organizer <ArrowRight size={17} />
            </button>
          </div>
        </section>

      </main>
    </MotionConfig>
  )
}
