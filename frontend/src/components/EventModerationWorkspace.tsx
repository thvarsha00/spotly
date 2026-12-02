import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  RefreshCw,
  Send,
  ShieldCheck,
  XCircle,
} from 'lucide-react'

type WorkspaceRole = 'organizer' | 'admin'
type EventStatus = 'draft' | 'pending_review' | 'published' | 'rejected'
type ReviewDecision = 'approved' | 'rejected'

type ModerationEvent = {
  id: string
  title: string
  city: string
  venue: string
  starts_at: string
  description: string
  category: string
  status: EventStatus
  submitted_at: string | null
  reviewed_at: string | null
  review_note: string | null
  created_at: string
  organizer_email?: string | null
  ticket_tiers: {
    id: string
    name: string
    price_paise: number
    available_quantity: number
    is_available: boolean
  }[]
}

type Props = {
  apiBaseUrl: string
  token: string
  role: WorkspaceRole
  refreshKey?: string
}

function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((item) => item.msg ?? 'Invalid input').join(', ')
    }
    if (!error.response) return 'Unable to connect to the Spotly server.'
    return `Request failed (${error.response.status}). Please try again.`
  }
  return 'Something went wrong. Please try again.'
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(value))
}

function statusStyle(status: EventStatus): string {
  const styles: Record<EventStatus, string> = {
    draft: 'border-white/15 bg-white/5 text-[#A3A3A0]',
    pending_review: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
    published: 'border-lime-400/30 bg-lime-400/10 text-[#D7FF00]',
    rejected: 'border-red-400/30 bg-red-400/10 text-red-300',
  }
  return styles[status]
}

function EventCard({
  event,
  role,
  busy,
  onSubmit,
  onReview,
}: {
  event: ModerationEvent
  role: WorkspaceRole
  busy: boolean
  onSubmit: (eventId: string) => void
  onReview: (eventId: string, decision: ReviewDecision, note: string) => void
}) {
  const [reviewNote, setReviewNote] = useState('')

  return (
    <article className="rounded-2xl border border-white/10 bg-[#101010] p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-lg font-bold text-[#F7F7F4]">{event.title}</h3>
          <p className="mt-1 text-sm text-[#A3A3A0]">
            {event.venue} · {event.city}
          </p>
        </div>
        <span className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize ${statusStyle(event.status)}`}>
          {event.status.replace('_', ' ')}
        </span>
      </div>

      <div className="mt-4 grid gap-2 text-sm text-[#A3A3A0] sm:grid-cols-2">
        <p> <span className="text-[#F7F7F4]">Starts:</span> {formatDate(event.starts_at)}</p>
        <p> <span className="text-[#F7F7F4]">Submitted:</span> {event.submitted_at ? formatDate(event.submitted_at) : 'Not submitted'}</p>
        {role === 'admin' && (
          <p className="sm:col-span-2">
            <span className="text-[#F7F7F4]">Organizer:</span> {event.organizer_email || 'Unknown'}
          </p>
        )}
      </div>

      <p className="mt-4 whitespace-pre-wrap text-sm leading-6 text-[#B9B9B3]">
        {event.description}
      </p>

      <div className="mt-4 flex flex-wrap gap-2">
        {event.ticket_tiers.map((tier) => (
          <span key={tier.id} className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-xs text-[#C7C7C0]">
            {tier.name} · ₹{(tier.price_paise / 100).toLocaleString('en-IN')}
          </span>
        ))}
      </div>

      {event.review_note && (
        <div className="mt-4 rounded-xl border border-red-400/20 bg-red-400/[0.06] p-4">
          <p className="text-xs font-bold uppercase tracking-wider text-red-300">
            Admin review note
          </p>
          <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[#E6C7C7]">
            {event.review_note}
          </p>
          {event.reviewed_at && (
            <p className="mt-2 text-xs text-[#A3A3A0]">
              Reviewed {formatDate(event.reviewed_at)}
            </p>
          )}
        </div>
      )}

      {role === 'organizer' && (event.status === 'draft' || event.status === 'rejected') && (
        <div className="mt-5 border-t border-white/10 pt-4">
          <p className="mb-3 text-xs leading-5 text-[#A3A3A0]">
            {event.status === 'rejected'
              ? 'Update your event details if needed, then resubmit it for review.'
              : 'Submit this draft to the Spotly admin team. It will remain hidden until approved.'}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => onSubmit(event.id)}
            className="inline-flex items-center gap-2 rounded-xl bg-[#D7FF00] px-4 py-3 text-sm font-bold text-[#050505] transition hover:bg-[#E4FF4D] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send size={16} />
            {busy ? 'Submitting...' : 'Submit for review'}
          </button>
        </div>
      )}

      {role === 'admin' && event.status === 'pending_review' && (
        <div className="mt-5 border-t border-white/10 pt-4">
          <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-[#A3A3A0]">
            Review note (optional)
          </label>
          <textarea
            rows={3}
            maxLength={2000}
            value={reviewNote}
            onChange={(eventChange) => setReviewNote(eventChange.target.value)}
            placeholder="Add feedback for the organizer..."
            className="w-full rounded-xl border border-white/10 bg-[#080808] px-4 py-3 text-sm text-[#F7F7F4] outline-none placeholder:text-[#666] focus:border-[#D7FF00]/50"
          />
          <div className="mt-3 flex flex-wrap gap-3">
            <button
              type="button"
              disabled={busy}
              onClick={() => onReview(event.id, 'approved', reviewNote)}
              className="inline-flex items-center gap-2 rounded-xl bg-[#D7FF00] px-4 py-3 text-sm font-bold text-[#050505] transition hover:bg-[#E4FF4D] disabled:opacity-50"
            >
              <CheckCircle2 size={16} />
              {busy ? 'Processing...' : 'Approve & publish'}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onReview(event.id, 'rejected', reviewNote)}
              className="inline-flex items-center gap-2 rounded-xl border border-red-400/30 bg-red-400/10 px-4 py-3 text-sm font-semibold text-red-300 transition hover:bg-red-400/20 disabled:opacity-50"
            >
              <XCircle size={16} />
              Reject event
            </button>
          </div>
        </div>
      )}
    </article>
  )
}

export default function EventModerationWorkspace({
  apiBaseUrl,
  token,
  role,
  refreshKey = '',
}: Props) {
  const [events, setEvents] = useState<ModerationEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [busyEventId, setBusyEventId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const loadEvents = async () => {
    setLoading(true)
    setError('')

    try {
      const endpoint = role === 'admin'
        ? `${apiBaseUrl}/admin/events?status=pending_review&limit=100`
        : `${apiBaseUrl}/events/mine?limit=100`

      const response = await axios.get<{ items: ModerationEvent[] }>(endpoint, {
        headers: { Authorization: `Bearer ${token}` },
        timeout: 15000,
      })

      setEvents(response.data.items)
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadEvents()
    }, 0)

    return () => window.clearTimeout(timer)
    // Refresh when a new organizer draft is created.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiBaseUrl, token, role, refreshKey])

  const handleSubmit = async (eventId: string) => {
    setBusyEventId(eventId)
    setError('')
    setNotice('')

    try {
      const response = await axios.post<ModerationEvent>(
        `${apiBaseUrl}/events/${eventId}/submit`,
        {},
        {
          headers: { Authorization: `Bearer ${token}` },
          timeout: 15000,
        },
      )

      setEvents((current) =>
        current.map((item) => item.id === eventId ? response.data : item),
      )
      setNotice('Your event has been submitted. It is now waiting for admin review.')
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setBusyEventId('')
    }
  }

  const handleReview = async (
    eventId: string,
    decision: ReviewDecision,
    note: string,
  ) => {
    setBusyEventId(eventId)
    setError('')
    setNotice('')

    try {
      await axios.patch(
        `${apiBaseUrl}/admin/events/${eventId}/review`,
        {
          decision,
          review_note: note.trim() || null,
        },
        {
          headers: { Authorization: `Bearer ${token}` },
          timeout: 15000,
        },
      )

      setEvents((current) => current.filter((item) => item.id !== eventId))
      setNotice(
        decision === 'approved'
          ? 'Event approved and published. It is now eligible to appear in public listings.'
          : 'Event rejected. The organizer can see your review note and resubmit it.',
      )
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setBusyEventId('')
    }
  }

  return (
    <section className="mt-7">
      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            {role === 'admin' ? (
              <ShieldCheck size={20} className="text-[#D7FF00]" />
            ) : (
              <Clock3 size={20} className="text-[#D7FF00]" />
            )}
            <h3 className="text-xl font-extrabold text-[#F7F7F4]">
              {role === 'admin' ? 'Event review queue' : 'Your events'}
            </h3>
          </div>
          <p className="mt-2 text-sm leading-6 text-[#A3A3A0]">
            {role === 'admin'
              ? 'Review submitted events before they become visible to customers.'
              : 'Track your event status and submit drafts for approval.'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadEvents()}
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/10 px-4 py-2.5 text-sm font-semibold text-[#D4D4CE] transition hover:bg-white/5 disabled:opacity-50"
        >
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-4 flex gap-2 rounded-xl border border-red-400/20 bg-red-400/[0.06] p-4 text-sm text-red-300">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          {error}
        </div>
      )}

      {notice && (
        <div className="mb-4 flex gap-2 rounded-xl border border-lime-400/20 bg-lime-400/[0.06] p-4 text-sm text-[#D7FF00]">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
          {notice}
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-white/10 bg-[#101010] p-8 text-center text-sm text-[#A3A3A0]">
          Loading events...
        </div>
      ) : events.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/15 bg-[#101010] px-6 py-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white/5 text-[#A3A3A0]">
            {role === 'admin' ? <ShieldCheck size={22} /> : <Clock3 size={22} />}
          </div>
          <h4 className="mt-4 font-bold text-[#F7F7F4]">
            {role === 'admin' ? 'No events waiting for review' : 'No events created yet'}
          </h4>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[#A3A3A0]">
            {role === 'admin'
              ? 'New organizer submissions will appear here.'
              : 'Create an event below. It will appear here as a draft until you submit it.'}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {events.map((event) => (
            <EventCard
              key={event.id}
              event={event}
              role={role}
              busy={busyEventId === event.id}
              onSubmit={handleSubmit}
              onReview={handleReview}
            />
          ))}
        </div>
      )}
    </section>
  )
}

