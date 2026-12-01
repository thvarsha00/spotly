import { useEffect, useState } from 'react'
import axios from 'axios'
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
        if (
          axios.isAxiosError(err) &&
          err.response?.status === 401
        ) {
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
      await axios.delete(
        `${apiBaseUrl}/bookings/${booking.id}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 10000,
        },
      )

      setNotice(`Your booking for "${booking.event_title}" has been cancelled.`)
      setReloadKey((current) => current + 1)
    } catch (err) {
      if (
        axios.isAxiosError(err) &&
        err.response?.status === 401
      ) {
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
  const otherHolds = data.holds.filter((hold) => hold.status !== 'active')
  const confirmedBookings = data.bookings.filter(
    (booking) => booking.status === 'confirmed',
  )
  const cancelledBookings = data.bookings.filter(
    (booking) => booking.status === 'cancelled',
  )

  return (
    <main className="min-h-[75vh] bg-[#fff9ef]">
      <section className="mx-auto max-w-[1100px] px-5 py-10 sm:px-8 sm:py-14">
        <button
          type="button"
          onClick={onBack}
          className="mb-8 inline-flex items-center gap-2 rounded-full border border-[#eadfd2] bg-[#131313] px-4 py-2.5 text-sm font-semibold text-[#51483f] transition hover:border-[#c9b7a5]"
        >
          <ArrowLeft size={16} />
          Back to events
        </button>

        <div className="mb-9 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[2px] text-[#b52420]">
              YOUR SPOTLY ACCOUNT
            </p>
            <h1 className="mt-2 text-3xl font-extrabold tracking-tight text-[#24211f] sm:text-4xl">
              My bookings
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-[#81766b]">
              Keep track of your ticket reservations and booking history.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setReloadKey((current) => current + 1)}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-full border border-[#eadfd2] bg-[#131313] px-4 py-2.5 text-sm font-semibold text-[#51483f] transition hover:bg-[#f8eee3] disabled:opacity-50"
          >
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>

        {notice && (
          <div className="mb-5 flex items-start gap-3 rounded-xl border border-[#cfe4d3] bg-[#f0f8f0] p-4 text-sm text-[#28643a]">
            <CheckCircle2 size={19} className="mt-0.5 shrink-0" />
            <p>{notice}</p>
          </div>
        )}

        {error && (
          <div className="mb-5 flex items-start gap-3 rounded-xl border border-[#f0d0ca] bg-[#fff3f0] p-4 text-sm text-[#a33b30]">
            <XCircle size={19} className="mt-0.5 shrink-0" />
            <div className="min-w-0 flex-1">
              <p>{error}</p>
              <button
                type="button"
                onClick={() => setReloadKey((current) => current + 1)}
                className="mt-2 font-bold underline underline-offset-2"
              >
                Try again
              </button>
            </div>
          </div>
        )}

        {loading ? (
          <div className="rounded-2xl border border-[#eee4d9] bg-[#131313] px-6 py-20 text-center">
            <RefreshCw size={30} className="mx-auto animate-spin text-[#b52420]" />
            <h2 className="mt-4 text-lg font-bold text-[#302a25]">
              Loading your bookings
            </h2>
            <p className="mt-2 text-sm text-[#8b8075]">
              Retrieving your reservations...
            </p>
          </div>
        ) : (
          <div className="space-y-10">
            <section>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-[#302a25]">
                    Temporary holds
                  </h2>
                  <p className="mt-1 text-sm text-[#8b8075]">
                    Short-lived reservations that have not been confirmed.
                  </p>
                </div>
                <span className="rounded-full bg-[#f8eadf] px-3 py-1.5 text-xs font-bold text-[#9b4b32]">
                  {activeHolds.length} active
                </span>
              </div>

              {data.holds.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[#e5d8ca] bg-[#131313] px-5 py-9 text-center">
                  <Clock3 size={25} className="mx-auto text-[#b8a99a]" />
                  <p className="mt-3 text-sm font-semibold text-[#655b51]">
                    No temporary holds
                  </p>
                  <p className="mt-1 text-xs text-[#978b7e]">
                    Tickets you temporarily reserve will appear here.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {data.holds.map((hold) => (
                    <article
                      key={hold.id}
                      className="rounded-2xl border border-[#eee4d9] bg-[#131313] p-5 sm:p-6"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <h3 className="text-base font-bold text-[#302a25]">
                            {hold.event_title}
                          </h3>
                          <p className="mt-1 text-sm text-[#81766b]">
                            {hold.ticket_type_name} · {hold.qty} {hold.qty === 1 ? 'ticket' : 'tickets'}
                          </p>
                        </div>
                        <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${
                          hold.status === 'active'
                            ? 'bg-[#fff1d9] text-[#95601b]'
                            : 'bg-[#f1efec] text-[#756b61]'
                        }`}>
                          {statusLabel(hold.status)}
                        </span>
                      </div>
                      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-[#8b8075]">
                        <span className="inline-flex items-center gap-1.5">
                          <CalendarDays size={14} />
                          Created {formatDate(hold.created_at)}
                        </span>
                        <span className="inline-flex items-center gap-1.5">
                          <Clock3 size={14} />
                          {hold.status === 'active'
                            ? `Expires ${formatDate(hold.expires_at)}`
                            : `Expiry ${formatDate(hold.expires_at)}`}
                        </span>
                      </div>
                    </article>
                  ))}
                </div>
              )}
              {otherHolds.length > 0 && (
                <p className="mt-3 text-xs text-[#95897d]">
                  Past holds are shown for your records.
                </p>
              )}
            </section>

            <section>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-[#302a25]">
                    Your bookings
                  </h2>
                  <p className="mt-1 text-sm text-[#8b8075]">
                    Confirmed tickets and your cancellation history.
                  </p>
                </div>
                <span className="rounded-full bg-[#e8f2e8] px-3 py-1.5 text-xs font-bold text-[#386b3d]">
                  {confirmedBookings.length} confirmed
                </span>
              </div>

              {data.bookings.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[#e5d8ca] bg-[#131313] px-5 py-10 text-center">
                  <Ticket size={27} className="mx-auto text-[#b8a99a]" />
                  <p className="mt-3 text-sm font-semibold text-[#655b51]">
                    No bookings yet
                  </p>
                  <p className="mt-1 text-xs text-[#978b7e]">
                    Once you confirm a ticket, it will appear here.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {data.bookings.map((booking) => (
                    <article
                      key={booking.id}
                      className="rounded-2xl border border-[#eee4d9] bg-[#131313] p-5 sm:p-6"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <h3 className="text-lg font-bold text-[#302a25]">
                            {booking.event_title}
                          </h3>
                          <p className="mt-1 text-sm text-[#81766b]">
                            {booking.ticket_type_name} · {booking.qty} {booking.qty === 1 ? 'ticket' : 'tickets'}
                          </p>
                        </div>
                        <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${
                          booking.status === 'confirmed'
                            ? 'bg-[#e8f2e8] text-[#386b3d]'
                            : 'bg-[#f1efec] text-[#756b61]'
                        }`}>
                          {statusLabel(booking.status)}
                        </span>
                      </div>

                      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-[#8b8075]">
                        <span className="inline-flex items-center gap-1.5">
                          <CalendarDays size={14} />
                          Booked {formatDate(booking.created_at)}
                        </span>
                        {booking.cancelled_at && (
                          <span className="inline-flex items-center gap-1.5">
                            <Clock3 size={14} />
                            Cancelled {formatDate(booking.cancelled_at)}
                          </span>
                        )}
                      </div>

                      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#f0e8df] pt-4">
                        <span className="break-all text-[11px] text-[#a09589]">
                          Booking ID: {booking.id}
                        </span>
                        {booking.status === 'confirmed' && (
                          <button
                            type="button"
                            onClick={() => void cancelBooking(booking)}
                            disabled={cancellingId !== null}
                            className="rounded-lg border border-[#e8c8c1] px-4 py-2.5 text-xs font-bold text-[#a33b30] transition hover:bg-[#fff3f0] disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {cancellingId === booking.id
                              ? 'Cancelling...'
                              : 'Cancel booking'}
                          </button>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              )}
              {cancelledBookings.length > 0 && (
                <p className="mt-3 text-xs text-[#95897d]">
                  {cancelledBookings.length} cancelled {cancelledBookings.length === 1 ? 'booking' : 'bookings'} retained in your history.
                </p>
              )}
            </section>

            <p className="rounded-xl border border-[#eee4d9] bg-[#fbf5ed] p-4 text-xs leading-5 text-[#887b6e]">
              Spotly booking confirmations are demo confirmations. No payment is collected and no refunds are processed.
            </p>
          </div>
        )}
      </section>
    </main>
  )
}