import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import axios from 'axios'
import { downloadTicketPdf } from '../utils/ticketPdf'
import {
  CalendarDays,
  CheckCircle2,
  Clock3,
  Download,
  MapPin,
  Sparkles,
  Ticket,
  UserRound,
  X,
} from 'lucide-react'

type TicketTier = {
  id: string
  name: string
  price_paise: number
  available_quantity: number
  is_available: boolean
}

type Hold = {
  id: string
  ticket_type_id: string
  qty: number
  status: string
  expires_at: string
  created_at: string
}

type HoldState = {
  id: string
  ticket_type_id: string
  qty: number
  status: string
  closed_at: string | null
}

type Booking = {
  id: string
  hold_id: string
  ticket_type_id: string
  qty: number
  status: 'confirmed'
  created_at: string
}

type BookingPanelProps = {
  eventId: string
  eventTitle: string
    eventCity: string
  eventVenue: string
  eventStartsAt: string
ticketTiers: TicketTier[]
  apiBaseUrl: string
  authToken: string
  onRequestAuth: () => void
  onSignedOut: () => void
  onViewBookings: () => void
  onInventoryChanged?: () => void
}

const TOKEN_KEY = 'spotly_access_token'
const HOLD_KEY = 'spotly_active_hold'
const IDEMPOTENCY_KEY_PREFIX = 'spotly_booking_idempotency'
const MAX_QTY = 10

function formatPrice(pricePaise: number) {
  return `₹${(pricePaise / 100).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`
}

function getApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') return detail

    if (Array.isArray(detail)) {
      return detail
        .map((item: { msg?: string }) => item.msg ?? 'Invalid input')
        .join(', ')
    }

    if (error.response?.status === 401) {
      return 'Your session has expired. Please sign in again.'
    }

    if (error.response?.status === 409) {
      return 'The requested tickets are no longer available. Please refresh the event and try again.'
    }

    if (!error.response) {
      return 'Could not connect to Spotly. Check that the backend is running.'
    }
  }

  return 'Something went wrong. Please try again.'
}

function readStoredHold(storageKey: string): Hold | null {
  try {
    const value = sessionStorage.getItem(storageKey)
    return value ? (JSON.parse(value) as Hold) : null
  } catch {
    sessionStorage.removeItem(storageKey)
    return null
  }
}

function getOrCreateIdempotencyKey(holdId: string): string {
  const storageKey = `${IDEMPOTENCY_KEY_PREFIX}:${holdId}`
  const existingKey = sessionStorage.getItem(storageKey)

  if (existingKey) return existingKey

  const newKey = crypto.randomUUID()
  sessionStorage.setItem(storageKey, newKey)

  return newKey
}

export default function BookingPanel({
  eventId,
  eventTitle,
  eventCity,
  eventVenue,
  eventStartsAt,
  ticketTiers,
  apiBaseUrl,
  authToken,
  onRequestAuth,
  onSignedOut,
  onViewBookings,
  onInventoryChanged,
}: BookingPanelProps) {
  const holdStorageKey = `${HOLD_KEY}:${eventId}`

  const availableTiers = useMemo(
    () =>
      ticketTiers.filter(
        (tier) => tier.is_available && tier.available_quantity > 0,
      ),
    [ticketTiers],
  )

  const [selectedTierId, setSelectedTierId] = useState(
    () => availableTiers[0]?.id ?? '',
  )

  // Keep the input as a string so users can temporarily clear it while typing.
  const [quantity, setQuantity] = useState('1')

  const token = authToken
  const onInventoryChangedRef = useRef(onInventoryChanged)

  useEffect(() => {
    onInventoryChangedRef.current = onInventoryChanged
  }, [onInventoryChanged])

  const [activeHold, setActiveHold] = useState<Hold | null>(() => {
    const stored = readStoredHold(holdStorageKey)
    return stored?.status === 'active' ? stored : null
  })
  const [booking, setBooking] = useState<Booking | null>(null)
  const [confirmLoading, setConfirmLoading] = useState(false)
  const [remainingSeconds, setRemainingSeconds] = useState(0)
  const [holdLoading, setHoldLoading] = useState(false)
  const [releaseLoading, setReleaseLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const selectedTier =
    availableTiers.find((tier) => tier.id === selectedTierId) ??
    availableTiers[0]

  const maxQuantity = selectedTier
    ? Math.min(MAX_QTY, selectedTier.available_quantity)
    : MAX_QTY

  const parsedQuantity = Number(quantity)

  const validQuantity =
    quantity.trim() !== '' &&
    Number.isInteger(parsedQuantity) &&
    parsedQuantity >= 1 &&
    parsedQuantity <= maxQuantity


  useEffect(() => {
    if (!activeHold) {
      return
    }

    const updateCountdown = () => {
      const seconds = Math.max(
        0,
        Math.ceil(
          (new Date(activeHold.expires_at).getTime() - Date.now()) / 1000,
        ),
      )

      setRemainingSeconds(seconds)

      if (seconds <= 0) {
        setActiveHold(null)
        onInventoryChangedRef.current?.()
        sessionStorage.removeItem(holdStorageKey)
        sessionStorage.removeItem(
          `${IDEMPOTENCY_KEY_PREFIX}:${activeHold.id}`,
        )
        setNotice(
          'Your five-minute ticket hold has expired. You can try again.',
        )
      }
    }

    updateCountdown()

    const timer = window.setInterval(updateCountdown, 1000)

    return () => window.clearInterval(timer)
  }, [activeHold, holdStorageKey])

  const createHold = async () => {
    if (!selectedTier || !token || !validQuantity) {
      setError('Please enter a valid ticket quantity.')
      return
    }

    setHoldLoading(true)
    setError('')
    setNotice('')

    try {
      const response = await axios.post<Hold>(
        `${apiBaseUrl}/holds`,
        {
          ticket_type_id: selectedTier.id,
          qty: parsedQuantity,
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 10000,
        },
      )

      setActiveHold(response.data)
      onInventoryChanged?.()
      sessionStorage.setItem(
        holdStorageKey,
        JSON.stringify(response.data),
      )

      setNotice(
        'Tickets temporarily reserved. Complete your next steps before the timer expires.',
      )
    } catch (err) {
      if (
        axios.isAxiosError(err) &&
        err.response?.status === 401
      ) {
        localStorage.removeItem(TOKEN_KEY)
        onSignedOut()
      }

      setError(getApiError(err))
    } finally {
      setHoldLoading(false)
    }
  }

  const confirmBooking = async () => {
    if (!activeHold || !token || confirmLoading) return

    setConfirmLoading(true)
    setError('')
    setNotice('')

    const idempotencyKey = getOrCreateIdempotencyKey(activeHold.id)

    try {
      const response = await axios.post<Booking>(
        `${apiBaseUrl}/bookings/confirm`,
        {
          hold_id: activeHold.id,
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
            'Idempotency-Key': idempotencyKey,
          },
          timeout: 15000,
        },
      )

      setBooking(response.data)
      setActiveHold(null)
      onInventoryChanged?.()

      sessionStorage.removeItem(holdStorageKey)
      sessionStorage.removeItem(
        `${IDEMPOTENCY_KEY_PREFIX}:${activeHold.id}`,
      )

      setNotice('Your booking has been confirmed successfully.')
    } catch (err) {
      if (
        axios.isAxiosError(err) &&
        err.response?.status === 409 &&
        err.response?.data?.detail === 'Hold has expired'
      ) {
        setActiveHold(null)
      onInventoryChanged?.()

        sessionStorage.removeItem(holdStorageKey)
        sessionStorage.removeItem(
          `${IDEMPOTENCY_KEY_PREFIX}:${activeHold.id}`,
        )

        setNotice(
          'Your ticket hold expired before confirmation. Please reserve tickets again.',
        )
      } else if (
        axios.isAxiosError(err) &&
        err.response?.status === 401
      ) {
        localStorage.removeItem(TOKEN_KEY)
        onSignedOut()
        setError('Your session has expired. Please sign in again.')
      } else {
        // Retain the hold and key so a retry replays the same request.
        setError(getApiError(err))
      }
    } finally {
      setConfirmLoading(false)
    }
  }

  const releaseHold = async () => {
    if (!activeHold || !token) return

    setReleaseLoading(true)
    setError('')
    setNotice('')

    try {
      await axios.delete<HoldState>(
        `${apiBaseUrl}/holds/${activeHold.id}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 10000,
        },
      )

      setActiveHold(null)
      onInventoryChanged?.()
      sessionStorage.removeItem(holdStorageKey)

      setNotice(
        'Your ticket hold has been released. The tickets are available again.',
      )
    } catch (err) {
      if (
        axios.isAxiosError(err) &&
        err.response?.status === 409
      ) {
        setActiveHold(null)
      onInventoryChanged?.()
        sessionStorage.removeItem(holdStorageKey)
        sessionStorage.removeItem(
          `${IDEMPOTENCY_KEY_PREFIX}:${activeHold.id}`,
        )

        setNotice(
          'This hold has already expired. Its tickets are being returned to inventory.',
        )
      } else {
        setError(getApiError(err))
      }
    } finally {
      setReleaseLoading(false)
    }
  }

  const signOut = () => {
    if (activeHold) {
      setError('Release your active ticket hold before signing out.')
      return
    }

    localStorage.removeItem(TOKEN_KEY)
        onSignedOut()
    setNotice('You have signed out.')
    setError('')
  }

  const timerText = `${String(
    Math.floor(remainingSeconds / 60),
  ).padStart(2, '0')}:${String(remainingSeconds % 60).padStart(2, '0')}`

  return (
    <aside className="h-fit rounded-[24px] border border-[#e4ecf7] bg-[#131313] p-6 shadow-[0_16px_45px_rgba(35,69,117,0.09)] lg:sticky lg:top-28 sm:p-7">
      <p className="text-xs font-bold uppercase tracking-[1.5px] text-[#A3A3A0]">
        TICKETS
      </p>

      <div className="mt-5 flex items-center gap-3">
        <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#1C1B1B] text-[#D7FF00]">
          <Ticket size={23} />
        </span>

        <div>
          <p className="text-xs text-[#A3A3A0]">Starting from</p>

          <p className="mt-0.5 text-3xl font-extrabold tracking-tight text-[#F7F7F4]">
            {availableTiers.length === 0
              ? 'Sold out'
              : formatPrice(
                  Math.min(
                    ...availableTiers.map((tier) => tier.price_paise),
                  ),
                )}
          </p>
        </div>
      </div>

      <div className="my-6 border-t border-dashed border-[#dce5f1]" />

      <h3 className="mb-4 text-sm font-bold text-[#F7F7F4]">
        Choose your tickets
      </h3>

      <div className="space-y-3">
        {ticketTiers.map((tier) => {
          const isAvailable =
            tier.is_available && tier.available_quantity > 0

          return (
            <label
              key={tier.id}
              className={`block rounded-xl border p-4 transition ${
                selectedTierId === tier.id
                  ? 'border-[#3979ec] bg-[#1C1B1B]'
                  : 'border-[rgba(247,247,244,0.12)]'
              } ${
                isAvailable
                  ? 'cursor-pointer'
                  : 'cursor-not-allowed opacity-55'
              }`}
            >
              <span className="flex items-center justify-between gap-3">
                <span className="flex min-w-0 items-start gap-3">
                  <input
                    type="radio"
                    name="spotly-ticket-tier"
                    value={tier.id}
                    checked={selectedTierId === tier.id}
                    disabled={!isAvailable || Boolean(activeHold)}
                    onChange={() => {
                      setSelectedTierId(tier.id)
                      setQuantity('1')
                      setError('')
                    }}
                    className="mt-1 accent-[#2864dc]"
                  />

                  <span>
                    <span className="block font-bold text-[#F7F7F4]">
                      {tier.name}
                    </span>

                    <span className="mt-1 block text-xs text-[#A3A3A0]">
                      {isAvailable
                        ? `${tier.available_quantity} available`
                        : 'Currently unavailable'}
                    </span>
                  </span>
                </span>

                <span className="shrink-0 font-extrabold text-[#D7FF00]">
                  {formatPrice(tier.price_paise)}
                </span>
              </span>
            </label>
          )
        })}
      </div>

      {selectedTier && !activeHold && (
        <div className="mt-5">
          <label
            htmlFor="spotly-ticket-quantity"
            className="mb-2 block text-sm font-semibold text-[#A3A3A0]"
          >
            Quantity (maximum {maxQuantity})
          </label>

          <input
            id="spotly-ticket-quantity"
            type="number"
            min={1}
            max={maxQuantity}
            step={1}
            value={quantity}
            onChange={(event) => {
              setQuantity(event.target.value)
              setError('')
            }}
            onBlur={() => {
              if (!validQuantity) {
                setQuantity('1')
              }
            }}
            className="w-full rounded-xl border border-[#dce5f1] px-4 py-3 text-sm font-semibold text-[#F7F7F4] outline-none focus:border-[#3979ec]"
          />

          <div className="mt-3 flex items-center justify-between text-sm">
            <span className="text-[#A3A3A0]">Subtotal</span>

            <strong className="text-[#F7F7F4]">
              {formatPrice(
                selectedTier.price_paise *
                  (validQuantity ? parsedQuantity : 0),
              )}
            </strong>
          </div>

          {!validQuantity && quantity !== '' && (
            <p className="mt-2 text-xs text-red-600">
              Enter a whole number between 1 and {maxQuantity}.
            </p>
          )}
        </div>
      )}

      {booking ? createPortal((
        <div className="fixed inset-0 z-[100] flex min-h-screen w-full items-center justify-center overflow-y-auto bg-[#050505] p-5 sm:p-8"><div className="relative my-auto w-full max-w-4xl overflow-hidden rounded-3xl border border-[#D7FF00]/25 bg-[#131313] p-6 shadow-2xl shadow-[#D7FF00]/5 sm:p-10">
          <div className="pointer-events-none absolute -right-8 -top-8 h-36 w-36 rounded-full bg-[#D7FF00]/10 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-10 -left-8 h-32 w-32 rounded-full bg-[#F000A8]/10 blur-3xl" />

          <div className="relative text-center">
            <div className="relative mx-auto mb-5 flex h-20 w-20 animate-bounce items-center justify-center rounded-full bg-[#D7FF00]/10">
              <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#D7FF00] text-black shadow-lg shadow-[#D7FF00]/20">
                <CheckCircle2 size={34} strokeWidth={2.5} />
              </div>
              <Sparkles className="absolute -right-3 top-0 text-[#D7FF00]" size={22} />
              <Sparkles className="absolute -bottom-1 -left-3 text-[#F000A8]" size={18} />
            </div>

            <span className="inline-flex items-center gap-2 rounded-full border border-[#D7FF00]/20 bg-[#D7FF00]/10 px-3 py-1 text-xs font-bold uppercase tracking-widest text-[#D7FF00]">
              <CheckCircle2 size={14} />
              Booking successful
            </span>

            <h2 className="mt-4 text-2xl font-black tracking-tight text-[#F7F7F4] sm:text-3xl">
              It&apos;s confirmed!
            </h2>

            <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-[#A3A3A0]">
              Thank you for booking with Spotly. Your next great experience starts here!
            </p>
          </div>

          <div className="relative mt-7 overflow-hidden rounded-2xl border border-white/10 bg-[#131313]">
            <div className="border-b border-dashed border-white/15 p-4 sm:p-5">
              <p className="text-xs font-bold uppercase tracking-widest text-[#A3A3A0]">
                Your event
              </p>
              <h3 className="mt-2 text-lg font-bold text-[#F7F7F4]">
                {eventTitle}
              </h3>

              <div className="mt-4 space-y-3 text-sm text-[#A3A3A0]">
                <div className="flex items-center gap-3">
                  <CalendarDays size={17} className="shrink-0 text-[#D7FF00]" />
                  <span>
                    {new Date(eventStartsAt).toLocaleString(undefined, {
                      dateStyle: 'long',
                      timeStyle: 'short',
                    })}
                  </span>
                </div>

                <div className="flex items-center gap-3">
                  <MapPin size={17} className="shrink-0 text-[#D7FF00]" />
                  <span>{eventVenue}, {eventCity}</span>
                </div>
              </div>
            </div>

            <div className="p-4 sm:p-5">
              <div className="mb-4 flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-widest text-[#A3A3A0]">
                  Ticket details
                </span>
                <Ticket size={18} className="text-[#D7FF00]" />
              </div>

              <div className="space-y-3 text-sm">
                <div className="flex justify-between gap-3">
                  <span className="text-[#A3A3A0]">Booking ID</span>
                  <span className="max-w-[180px] break-all text-right font-semibold text-[#F7F7F4]">
                    {booking.id}
                  </span>
                </div>

                <div className="flex justify-between gap-3">
                  <span className="text-[#A3A3A0]">Ticket type</span>
                  <span className="text-right font-semibold text-[#F7F7F4]">
                    {ticketTiers.find(
                      (tier) => tier.id === booking.ticket_type_id,
                    )?.name ?? 'Ticket'}
                  </span>
                </div>

                <div className="flex justify-between">
                  <span className="text-[#A3A3A0]">Quantity</span>
                  <span className="font-semibold text-[#F7F7F4]">
                    {booking.qty}
                  </span>
                </div>

                <div className="flex justify-between">
                  <span className="text-[#A3A3A0]">Status</span>
                  <span className="font-bold capitalize text-[#D7FF00]">
                    {booking.status}
                  </span>
                </div>

                <div className="my-3 border-t border-dashed border-white/15" />

                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold text-[#A3A3A0]">Total amount</span>
                  <span className="text-xl font-black text-[#D7FF00]">
                    {formatPrice(
                      (ticketTiers.find(
                        (tier) => tier.id === booking.ticket_type_id,
                      )?.price_paise ?? 0) * booking.qty,
                    )}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              const bookedTier = ticketTiers.find(
                (tier) => tier.id === booking.ticket_type_id,
              )

              if (!bookedTier) return

              downloadTicketPdf({
                bookingId: booking.id,
                eventTitle,
                eventCity,
                eventVenue,
                eventStartsAt,
                ticketTypeName: bookedTier.name,
                quantity: booking.qty,
                unitPricePaise: bookedTier.price_paise,
                bookedAt: booking.created_at,
              })
            }}
            className="relative mt-5 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#D7FF00] px-4 py-3.5 text-sm font-extrabold text-black transition hover:-translate-y-0.5 hover:bg-[#E4FF4D] hover:shadow-lg hover:shadow-[#D7FF00]/10"
          >
            <Download size={18} />
            Download booking receipt
          </button>

          <button
            type="button"
            onClick={onViewBookings}
            className="relative mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/[0.04] px-4 py-3.5 text-sm font-bold text-[#F7F7F4] transition hover:border-[#D7FF00]/50 hover:bg-white/[0.08] hover:text-[#D7FF00]"
          >
            <Ticket size={18} />
            View my bookings
          </button>

          <p className="relative mt-4 text-center text-xs leading-5 text-[#A3A3A0]">
            Demo confirmation only. No payment was collected or processed.
            This receipt is not a valid entry ticket.
          </p>
        </div></div>
      ), document.body) : activeHold ? (
        <div className="mt-6 rounded-2xl border border-[#cfe0ff] bg-[#1C1B1B] p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-bold text-[#F7F7F4]">
              Temporary hold active
            </p>

            <span className="inline-flex items-center gap-1 rounded-full bg-[#131313] px-2.5 py-1 text-xs font-bold text-[#D7FF00]">
              <Clock3 size={13} />
              {timerText}
            </span>
          </div>

          <p className="mt-2 text-xs leading-5 text-[#A3A3A0]">
            {activeHold.qty} ticket(s) are held for this event. This is not a
            confirmed booking.
          </p>

          <button
            type="button"
            onClick={releaseHold}
            disabled={releaseLoading}
            className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-[#d4e1f5] bg-[#131313] px-4 py-3 text-sm font-bold text-[#A3A3A0] transition hover:bg-[#1C1B1B] disabled:opacity-60"
          >
            <X size={16} />
            {releaseLoading ? 'Releasing…' : 'Release hold'}
          </button>

          <button
            type="button"
            onClick={confirmBooking}
            disabled={confirmLoading || releaseLoading || remainingSeconds <= 0}
            className="mt-3 w-full rounded-xl bg-[#D7FF00] text-[#050505] px-4 py-3 text-sm font-bold text-white shadow-md shadow-blue-200 transition hover:bg-[#E4FF4D] disabled:cursor-not-allowed disabled:bg-[#a9bee3]"
          >
            {confirmLoading ? 'Confirming booking…' : 'Confirm booking'}
          </button>
        </div>
      ) : token ? (
        <div className="mt-6">
          <p className="mb-3 flex items-center gap-2 text-xs font-semibold text-[#A3A3A0]">
            <UserRound size={15} />
            Signed in
          </p>

          <button
            type="button"
            onClick={createHold}
            disabled={
              !selectedTier ||
              holdLoading ||
              !selectedTier.is_available ||
              !validQuantity
            }
            className="w-full rounded-xl bg-[#D7FF00] text-[#050505] px-5 py-4 text-sm font-bold text-white shadow-md shadow-blue-200 transition hover:bg-[#E4FF4D] disabled:cursor-not-allowed disabled:bg-[#a9bee3]"
          >
            {holdLoading
              ? 'Reserving tickets…'
              : 'Hold tickets for 5 minutes'}
          </button>

          <button
            type="button"
            onClick={signOut}
            className="mt-3 w-full text-xs font-semibold text-[#A3A3A0] hover:text-[#D7FF00]"
          >
            Sign out
          </button>
        </div>
      ) : (
        <div className="mt-6 rounded-2xl border border-[rgba(247,247,244,0.12)] bg-[#131313] p-4">
          <div className="mb-3 flex items-center gap-2">
            <Ticket size={17} className="text-[#D7FF00]" />
            <p className="text-sm font-bold text-[#F7F7F4]">
              Sign in to reserve tickets
            </p>
          </div>

          <p className="mb-4 text-xs leading-5 text-[#A3A3A0]">
            Sign in or create your Spotly customer account to reserve tickets
            and manage your booking.
          </p>

          <button
            type="button"
            onClick={onRequestAuth}
            className="w-full rounded-xl bg-[#D7FF00] text-[#050505] px-5 py-3.5 text-sm font-bold text-white transition hover:bg-[#E4FF4D]"
          >
            Continue to sign in
          </button>
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-xl bg-red-50 p-3 text-xs leading-5 text-red-700"
        >
          {error}
        </p>
      )}

      {notice && (
        <p
          role="status"
          className="mt-4 rounded-xl bg-[#f0f7ff] p-3 text-xs leading-5 text-[#A3A3A0]"
        >
          {notice}
        </p>
      )}

      <div className="mt-6 rounded-xl bg-[#1C1B1B] p-4">
        <p className="text-xs font-semibold text-[#A3A3A0]">
          Five-minute temporary reservation
        </p>

        <p className="mt-1 text-xs leading-5 text-[#A3A3A0]">
          A hold temporarily reserves inventory. It does not confirm a booking
          or process payment. Event times are displayed in IST.
        </p>
      </div>

      <p className="mt-3 text-center text-[11px] leading-5 text-[#A3A3A0]">
        {eventTitle}
      </p>
    </aside>
  )
}








