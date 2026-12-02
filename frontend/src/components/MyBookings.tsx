import { useEffect, useState } from 'react'
import axios from 'axios'
import { downloadTicketPdf } from '../utils/ticketPdf'
import { motion, MotionConfig } from 'motion/react'
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Clock3,
  RefreshCw,
  Ticket,
  XCircle,
} from 'lucide-react'

type HoldHistoryItem = {
  id: string
  ticket_type_id: string
  ticket_type_name: string
  event_id: string
  event_title: string
  qty: number
  status: string
  expires_at: string
  created_at: string
  closed_at: string | null
}

type BookingHistoryItem = {
  id: string
  hold_id: string
  ticket_type_id: string
  ticket_type_name: string
  event_id: string
  event_title: string
  ticket_price_paise: number
  event_city: string
  event_venue: string
  event_starts_at: string
  qty: number
  status: 'confirmed' | 'cancelled'
  created_at: string
  cancelled_at: string | null
}

type MyBookingsResponse = {
  holds: HoldHistoryItem[]
  bookings: BookingHistoryItem[]
}

type MyBookingsProps = {
  apiBaseUrl: string
  token: string
  onBack: () => void
  onSignedOut: () => void
  onInventoryChanged?: () => void
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(value))
}

function formatCountdown(expiresAt: string, nowMs: number): string {
  const diffSec = Math.max(
    0,
    Math.floor((new Date(expiresAt).getTime() - nowMs) / 1000),
  )
  const mins = Math.floor(diffSec / 60)
  const secs = diffSec % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

function getApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') return detail

    if (error.code === 'ECONNABORTED') {
      return 'The server took too long to respond. Please try again.'
    }

    if (!error.response) {
      return 'Unable to connect to Spotly. Check that the backend is running.'
    }

    return `The server returned an error (${error.response.status}). Please try again.`
  }

  return 'Something went wrong. Please try again.'
}

function statusLabel(status: string): string {
  return status.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export default function MyBookings({
  apiBaseUrl,
  token,
  onBack,
  onSignedOut,
  onInventoryChanged,
}: MyBookingsProps) {
  const [data, setData] = useState<MyBookingsResponse>({
    holds: [],
    bookings: [],
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [cancellingId, setCancellingId] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowMs(Date.now())
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    let active = true

    const loadBookings = async () => {
      setLoading(true)
      setError(null)

      try {
        const response = await axios.get<MyBookingsResponse>(
          `${apiBaseUrl}/bookings/me`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
            timeout: 10000,
          },
        )

        if (active) setData(response.data)
      } catch (err) {
        if (axios.isAxiosError(err) && err.response?.status === 401) {
          localStorage.removeItem('spotly_access_token')
          if (active) onSignedOut()
          return
        }

        if (active) setError(getApiError(err))
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadBookings()

    return () => {
      active = false
    }
  }, [apiBaseUrl, token, reloadKey, onSignedOut])

  const cancelBooking = async (booking: BookingHistoryItem) => {
    const confirmed = window.confirm(
      `Cancel your booking for "${booking.event_title}"? The ticket inventory will be restored. No payment or refund is processed by this demo.`,
    )

    if (!confirmed) return

    setCancellingId(booking.id)
    setNotice(null)
    setError(null)

    try {
      await axios.delete(`${apiBaseUrl}/bookings/${booking.id}`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
        timeout: 10000,
      })

      setNotice(`Your booking for "${booking.event_title}" has been cancelled.`)
      setReloadKey((current) => current + 1)
      onInventoryChanged?.()
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 401) {
        localStorage.removeItem('spotly_access_token')
        onSignedOut()
        return
      }

      setError(getApiError(err))
    } finally {
      setCancellingId(null)
    }
  }

  const activeHolds = data.holds.filter((hold) => hold.status === 'active')
  const confirmedBookings = data.bookings.filter(
    (booking) => booking.status === 'confirmed',
  )
  const cancelledBookings = data.bookings.filter(
    (booking) => booking.status === 'cancelled',
  )

  return (
    <MotionConfig reducedMotion="user">
      <main className="min-h-[75vh] bg-[#050505] text-[#F7F7F4]">
        <section className="mx-auto max-w-[1160px] px-5 py-10 sm:px-8 sm:py-14">
          <button
            type="button"
            onClick={onBack}
            className="mb-8 inline-flex items-center gap-2 rounded-lg border border-[rgba(247,247,244,0.16)] bg-[#131313] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] transition hover:border-[#D7FF00] hover:text-[#D7FF00]"
          >
            <ArrowLeft size={16} />
            Back to events
          </button>

          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="section-eyebrow">TICKET ACCOUNT</p>
              <h1 className="section-title mt-2">MY BOOKINGS</h1>
              <p className="mt-2 max-w-xl text-sm leading-6 text-[#A3A3A0]">
                Track active 5-minute holds, confirmed tickets, and historical
                reservations.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setReloadKey((current) => current + 1)}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-[rgba(247,247,244,0.16)] bg-[#131313] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4] transition hover:border-[#D7FF00] hover:text-[#D7FF00] disabled:opacity-50"
            >
              <RefreshCw
                size={15}
                className={loading ? 'animate-spin text-[#D7FF00]' : ''}
              />
              Refresh
            </button>
          </div>

          {/* Summary Strip */}
          <div className="mb-10 grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#A3A3A0]">
                Confirmed
              </p>
              <p className="mt-2 font-editorial text-4xl text-[#D7FF00]">
                {confirmedBookings.length}
              </p>
            </div>
            <div className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#A3A3A0]">
                Active Holds
              </p>
              <p className="mt-2 font-editorial text-4xl text-[#F7F7F4]">
                {activeHolds.length}
              </p>
            </div>
            <div className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5">
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#A3A3A0]">
                Cancelled
              </p>
              <p className="mt-2 font-editorial text-4xl text-[#A3A3A0]">
                {cancelledBookings.length}
              </p>
            </div>
          </div>

          {notice && (
            <div className="mb-6 flex items-start gap-3 rounded-xl border border-[#D7FF00]/40 bg-[#131313] p-4 text-sm text-[#D7FF00]">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {error && (
            <div className="mb-6 flex items-start gap-3 rounded-xl border border-[#F000A8]/50 bg-[#131313] p-4 text-sm text-[#F000A8]">
              <XCircle size={18} className="mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] px-6 py-20 text-center">
              <RefreshCw
                size={30}
                className="mx-auto animate-spin text-[#D7FF00]"
              />
              <h2 className="mt-4 font-editorial text-3xl text-[#F7F7F4]">
                LOADING YOUR BOOKINGS
              </h2>
              <p className="mt-2 text-sm text-[#A3A3A0]">
                Fetching active holds and confirmed tickets...
              </p>
            </div>
          ) : (
            <div className="space-y-12">
              {/* Active Holds Section */}
              <section>
                <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="font-editorial text-3xl tracking-wide text-[#F7F7F4]">
                      ACTIVE HOLDS
                    </h2>
                    <p className="mt-1 text-sm text-[#A3A3A0]">
                      Temporary 5-minute reservations awaiting confirmation.
                    </p>
                  </div>
                  <span className="rounded border border-[rgba(247,247,244,0.16)] bg-[#131313] px-3 py-1.5 text-xs font-bold uppercase tracking-wider text-[#D7FF00]">
                    {activeHolds.length} active
                  </span>
                </div>

                {activeHolds.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[rgba(247,247,244,0.18)] bg-[#131313] px-5 py-10 text-center">
                    <Clock3 size={26} className="mx-auto text-[#A3A3A0]" />
                    <p className="mt-3 text-sm font-semibold text-[#F7F7F4]">
                      No active holds
                    </p>
                    <p className="mt-1 text-xs text-[#A3A3A0]">
                      Select tickets on any event page to start a 5-minute hold.
                    </p>
                  </div>
                ) : (
                  <div className="grid gap-4 md:grid-cols-2">
                    {activeHolds.map((hold, idx) => (
                      <motion.article
                        key={hold.id}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25, delay: idx * 0.04 }}
                        className="rounded-xl border border-[#751BFF]/50 bg-[#131313] p-5 sm:p-6"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0">
                            <h3 className="font-editorial text-2xl tracking-wide text-[#F7F7F4]">
                              {hold.event_title}
                            </h3>
                            <p className="mt-1 text-sm text-[#A3A3A0]">
                              {hold.ticket_type_name} · {hold.qty}{' '}
                              {hold.qty === 1 ? 'ticket' : 'tickets'}
                            </p>
                          </div>
                          <span className="rounded bg-[#751BFF] px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider text-[#F7F7F4]">
                            {formatCountdown(hold.expires_at, nowMs)}
                          </span>
                        </div>

                        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-[#A3A3A0]">
                          <span className="inline-flex items-center gap-1.5">
                            <Clock3 size={14} className="text-[#D7FF00]" />
                            Expires {formatDate(hold.expires_at)}
                          </span>
                        </div>

                        <div className="mt-4 border-t border-[rgba(247,247,244,0.1)] pt-3">
                          <span className="break-all text-[11px] text-[#A3A3A0]">
                            Hold ID: {hold.id}
                          </span>
                        </div>
                      </motion.article>
                    ))}
                  </div>
                )}
              </section>

              {/* My Bookings Section */}
              <section>
                <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="font-editorial text-3xl tracking-wide text-[#F7F7F4]">
                      BOOKING HISTORY
                    </h2>
                    <p className="mt-1 text-sm text-[#A3A3A0]">
                      Confirmed tickets and cancelled reservations.
                    </p>
                  </div>
                  <span className="rounded border border-[rgba(247,247,244,0.16)] bg-[#131313] px-3 py-1.5 text-xs font-bold uppercase tracking-wider text-[#F7F7F4]">
                    {data.bookings.length} total
                  </span>
                </div>

                {data.bookings.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[rgba(247,247,244,0.18)] bg-[#131313] px-5 py-12 text-center">
                    <Ticket size={28} className="mx-auto text-[#D7FF00]" />
                    <p className="mt-3 text-sm font-semibold text-[#F7F7F4]">
                      No bookings yet
                    </p>
                    <p className="mt-1 text-xs text-[#A3A3A0]">
                      Once you confirm a ticket, your booking receipt will appear
                      here.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {data.bookings.map((booking, idx) => (
                      <motion.article
                        key={booking.id}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25, delay: idx * 0.04 }}
                        className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-5 transition hover:border-[rgba(247,247,244,0.25)] sm:p-6"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0">
                            <h3 className="font-editorial text-2xl tracking-wide text-[#F7F7F4]">
                              {booking.event_title}
                            </h3>
                            <p className="mt-1 text-sm text-[#A3A3A0]">
                              {booking.ticket_type_name} · {booking.qty}{' '}
                              {booking.qty === 1 ? 'ticket' : 'tickets'}
                            </p>
                          </div>
                          <span
                            className={`rounded px-3 py-1 text-xs font-extrabold uppercase tracking-wider ${
                              booking.status === 'confirmed'
                                ? 'bg-[#D7FF00] text-[#050505]'
                                : 'border border-[rgba(247,247,244,0.18)] bg-[#1C1B1B] text-[#A3A3A0]'
                            }`}
                          >
                            {statusLabel(booking.status)}
                          </span>
                        </div>

                        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-[#A3A3A0]">
                          <span className="inline-flex items-center gap-1.5">
                            <CalendarDays size={14} className="text-[#D7FF00]" />
                            Booked {formatDate(booking.created_at)}
                          </span>
                          {booking.cancelled_at && (
                            <span className="inline-flex items-center gap-1.5">
                              <Clock3 size={14} />
                              Cancelled {formatDate(booking.cancelled_at)}
                            </span>
                          )}
                        </div>

                        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[rgba(247,247,244,0.1)] pt-4">
                          <span className="break-all text-[11px] text-[#A3A3A0]">
                            Booking ID: {booking.id}
                          </span>
                          {booking.status === 'confirmed' && (
                            <>
                              <button
      type="button"
      onClick={() =>
        downloadTicketPdf({
          bookingId: booking.id,
          eventTitle: booking.event_title,
          eventCity: booking.event_city,
          eventVenue: booking.event_venue,
          eventStartsAt: booking.event_starts_at,
          ticketTypeName: booking.ticket_type_name,
          quantity: booking.qty,
          unitPricePaise: booking.ticket_price_paise,
          bookedAt: booking.created_at,
        })
      }
      className="rounded-lg border border-[#D7FF00]/50 px-4 py-2 text-xs font-semibold text-[#D7FF00] transition hover:bg-[#D7FF00] hover:text-black"
    >
      Download PDF
    </button>

    <button
                              type="button"
                              onClick={() => void cancelBooking(booking)}
                              disabled={cancellingId !== null}
                              className="rounded-lg border border-[#F000A8]/50 bg-[#1C1B1B] px-4 py-2 text-xs font-bold uppercase tracking-wider text-[#F000A8] transition hover:bg-[#F000A8] hover:text-[#F7F7F4] disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {cancellingId === booking.id
                                ? 'Cancelling...'
                                : 'Cancel booking'}
                            </button>
                            </>
                          )}
                        </div>
                      </motion.article>
                    ))}
                  </div>
                )}
              </section>

              <p className="rounded-xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-4 text-xs leading-5 text-[#A3A3A0]">
                Spotly booking confirmations are demo confirmations. No real
                payment is collected and no refunds are processed.
              </p>
            </div>
          )}
        </section>
      </main>
    </MotionConfig>
  )
}
