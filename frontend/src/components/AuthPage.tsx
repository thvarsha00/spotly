import { useState, type FormEvent } from 'react'
import axios from 'axios'
import {
  ArrowRight,
  CalendarDays,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  MapPin,
  ShieldCheck,
  Sparkles,
  Ticket,
  Zap,
} from 'lucide-react'
import SpotlyLogo from './SpotlyLogo'

type AccountRole = 'customer' | 'organizer'
type AuthMode = 'login' | 'register'

type AuthPageProps = {
  apiBaseUrl: string
  initialRole: AccountRole
  initialMode?: AuthMode
  onBack: () => void
  onAuthenticated: (token: string, role: string) => void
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
      return 'Incorrect email or password. Please try again.'
    }

    if (error.response?.status === 409) {
      return 'An account with this email already exists. Try signing in.'
    }

    if (!error.response) {
      return 'Unable to connect to Spotly. Check that the backend is running.'
    }

    return `Request failed (${error.response.status}). Please try again.`
  }

  return 'Something went wrong. Please try again.'
}

export default function AuthPage({
  apiBaseUrl,
  initialRole,
  initialMode = 'register',
  onAuthenticated,
}: AuthPageProps) {
  const [mode, setMode] = useState<AuthMode>(initialMode)
  const [role, setRole] = useState<AccountRole>(initialRole)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const isRegister = mode === 'register'

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')

    if (password.length < 8) {
      setError('Password must contain at least 8 characters.')
      return
    }

    if (new TextEncoder().encode(password).length > 72) {
      setError('Password must not exceed 72 UTF-8 bytes.')
      return
    }

    setLoading(true)

    try {
      if (isRegister) {
        await axios.post(
          `${apiBaseUrl}/auth/register`,
          {
            email: email.trim(),
            password,
            role,
          },
          { timeout: 15000 },
        )
      }

      const loginResponse = await axios.post<TokenResponse>(
        `${apiBaseUrl}/auth/login`,
        {
          email: email.trim(),
          password,
        },
        { timeout: 15000 },
      )

      const token = loginResponse.data.access_token

      const profileResponse = await axios.get<UserProfile>(
        `${apiBaseUrl}/auth/me`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          timeout: 15000,
        },
      )

      const profile = profileResponse.data

      if (
        profile.role !== 'customer' &&
        profile.role !== 'organizer' &&
        profile.role !== 'admin'
      ) {
        throw new Error('This account has an unsupported role.')
      }

      localStorage.setItem('spotly_access_token', token)
      setPassword('')
      onAuthenticated(token, profile.role)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main
      className="min-h-screen bg-[#050505] p-3 sm:p-5 lg:p-7"
      style={{ fontFamily: "'Plus Jakarta Sans', sans-serif" }}
    >
      <div className="mx-auto grid min-h-[calc(100vh-24px)] max-w-[1440px] overflow-hidden rounded-[28px] bg-[#131313] shadow-[0_18px_60px_rgba(65,45,25,0.09)] lg:min-h-[calc(100vh-56px)] lg:grid-cols-[1.02fr_0.98fr]">

        {/* LEFT: PLAYFUL EDITORIAL POSTER */}
        <section className="relative flex min-h-[390px] flex-col justify-between overflow-hidden bg-[#F4EDE1] p-6 sm:p-10 lg:min-h-[780px] lg:p-12 xl:p-14">

          <div className="pointer-events-none absolute -right-20 -top-24 h-80 w-80 rounded-full bg-[#D7FF00] text-[#050505]/50 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-20 -left-20 h-80 w-80 rounded-full bg-[#D7FF00] text-[#050505]/20 blur-3xl" />
          <div className="pointer-events-none absolute bottom-24 right-10 h-56 w-56 rounded-full bg-[#4C7DFF]/20 blur-3xl" />

          <div className="relative z-10 flex items-center justify-between">
            <SpotlyLogo size="md" />

            <span className="hidden items-center gap-2 rounded-full bg-[#131313]/75 px-4 py-2 text-[10px] font-extrabold uppercase tracking-[0.13em] text-[#5A403D] shadow-sm sm:inline-flex">
              <span className="h-2 w-2 rounded-full bg-[#D7FF00]" />
              Made for real moments
            </span>
          </div>

          <div className="relative z-10 mx-auto w-full max-w-[570px] py-12 lg:py-8">

            <div className="mb-6 inline-flex -rotate-2 items-center gap-2 rounded-full bg-[#D7FF00] text-[#050505] px-4 py-2 text-[10px] font-extrabold uppercase tracking-[0.12em] text-[#F7F7F4] shadow-sm">
              <Zap size={14} fill="currentColor" />
              Your next adventure starts here
            </div>

            <h1
              className="max-w-[590px] text-[43px] font-extrabold leading-[1.04] tracking-[-2px] text-[#F7F7F4] sm:text-[54px] lg:text-[58px] xl:text-[68px]"
              style={{ fontFamily: "'Rubik', sans-serif" }}
            >
              Find your people.
              <span className="mt-1 block text-[#D7FF00]">
                Find your moment.
              </span>
            </h1>

            <p className="mt-6 max-w-[420px] text-sm leading-7 text-[#A3A3A0] sm:text-base">
              From live music and creative workshops to unforgettable
              experiences. Your next favourite memory is closer than you think.
            </p>

            {/* Decorative ticket illustration */}
            <div className="relative mx-auto mt-12 max-w-[440px] sm:mt-16">

              <div className="absolute -inset-4 rotate-3 rounded-[28px] bg-[#D7FF00] text-[#050505]/10" />

              <div className="relative -rotate-2 rounded-[20px] bg-[#131313] p-5 shadow-[0_16px_40px_rgba(50,35,20,0.12)] transition-transform duration-300 hover:rotate-0 sm:p-7">

                <div className="absolute -left-3 top-1/2 h-7 w-7 -translate-y-1/2 rounded-full bg-[#F4EDE1]" />
                <div className="absolute -right-3 top-1/2 h-7 w-7 -translate-y-1/2 rounded-full bg-[#F4EDE1]" />

                <div className="flex items-center justify-between border-b-2 border-dashed border-[#E8DFD1] pb-5">
                  <div>
                    <p className="text-[10px] font-extrabold uppercase tracking-[0.15em] text-[#A3A3A0]">
                      YOUR SPOTLY PASS
                    </p>
                    <h3
                      className="mt-2 text-2xl font-bold text-[#F7F7F4]"
                      style={{ fontFamily: "'Rubik', sans-serif" }}
                    >
                      Good times ahead.
                    </h3>
                  </div>

                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#D7FF00] text-[#050505] text-white">
                    <Ticket size={25} />
                  </div>
                </div>

                <div className="flex items-center justify-between gap-3 pt-5">
                  <div>
                    <p className="text-[9px] font-bold uppercase tracking-[0.12em] text-[#A3A3A0]">
                      THE PLAN
                    </p>
                    <p className="mt-1 text-sm font-bold text-[#F7F7F4]">
                      Make it memorable.
                    </p>
                  </div>

                  <div className="flex -space-x-2">
                    <span className="h-9 w-9 rounded-full border-[3px] border-[#131313] bg-[#FF8FC7]" />
                    <span className="h-9 w-9 rounded-full border-[3px] border-[#131313] bg-[#4C7DFF]" />
                    <span className="h-9 w-9 rounded-full border-[3px] border-[#131313] bg-[#D7FF00]" />
                    <span className="flex h-9 w-9 items-center justify-center rounded-full border-[3px] border-[#131313] bg-[#D7FF00] text-[#050505] text-xs font-extrabold text-[#F7F7F4]">
                      +
                    </span>
                  </div>
                </div>
              </div>

              <div className="absolute -right-2 -top-7 rotate-6 rounded-full bg-[#4C7DFF] px-4 py-2 text-[10px] font-extrabold uppercase tracking-wider text-white shadow-md sm:-right-8">
                Make some memories!
              </div>

              <div className="absolute -bottom-7 -left-2 -rotate-6 rounded-full bg-[#D7FF00] px-4 py-2 text-[10px] font-extrabold uppercase tracking-wider text-[#F7F7F4] shadow-md sm:-left-8">
                Your seat is waiting
              </div>
            </div>
          </div>

          <div className="relative z-10 flex items-center justify-between gap-3 pt-8 text-[10px] font-semibold text-[#A3A3A0]">
            <span>Discover. Show up. Experience more.</span>
            <span>© 2026 Spotly</span>
          </div>
        </section>

        {/* RIGHT: AUTHENTICATION FORM */}
        <section className="flex min-h-[650px] flex-col justify-center bg-[#131313] px-5 py-10 sm:px-12 lg:px-12 xl:px-16">

          <div className="mx-auto w-full max-w-[460px]">

            <div className="mb-8 flex items-center justify-between">
              <div>
                <p className="text-[10px] font-extrabold uppercase tracking-[0.16em] text-[#B52420]">
                  SPOTLY MEMBERSHIP
                </p>
                <p className="mt-1 text-xs text-[#A3A3A0]">
                  A little closer to your next experience
                </p>
              </div>

              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#FFF0ED] text-[#B52420]">
                <Sparkles size={21} />
              </div>
            </div>

            <div className="mb-7">
              <h2
                className="text-[32px] font-extrabold leading-tight tracking-[-1px] text-[#F7F7F4] sm:text-[38px]"
                style={{ fontFamily: "'Rubik', sans-serif" }}
              >
                {isRegister ? 'Create your pass.' : 'Welcome back.'}
              </h2>

              <p className="mt-3 text-sm leading-6 text-[#A3A3A0]">
                {isRegister
                  ? 'Join Spotly and find experiences worth showing up for.'
                  : 'Sign in and pick up where your next adventure begins.'}
              </p>
            </div>

            {/* Sign up / Login tabs */}
            <div className="mb-7 flex rounded-full bg-[#FAF3E7] p-1.5">
              <button
                type="button"
                onClick={() => {
                  setMode('register')
                  setError('')
                }}
                className={`flex-1 rounded-full px-4 py-3 text-sm font-bold transition-all ${
                  isRegister
                    ? 'bg-[#131313] text-[#F7F7F4] shadow-[0_2px_8px_rgba(26,26,26,0.09)]'
                    : 'text-[#A3A3A0] hover:text-[#F7F7F4]'
                }`}
              >
                Sign up
              </button>

              <button
                type="button"
                onClick={() => {
                  setMode('login')
                  setError('')
                }}
                className={`flex-1 rounded-full px-4 py-3 text-sm font-bold transition-all ${
                  !isRegister
                    ? 'bg-[#131313] text-[#F7F7F4] shadow-[0_2px_8px_rgba(26,26,26,0.09)]'
                    : 'text-[#A3A3A0] hover:text-[#F7F7F4]'
                }`}
              >
                Log in
              </button>
            </div>

            {/* Account role */}
            {isRegister && (
              <div className="mb-6">
                <p className="mb-3 text-[10px] font-extrabold uppercase tracking-[0.13em] text-[#A3A3A0]">
                  I'M HERE TO
                </p>

                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setRole('customer')}
                    className={`rounded-2xl border-2 p-4 text-left transition-all ${
                      role === 'customer'
                        ? 'border-[#4C7DFF] bg-[#EEF2FF]'
                        : 'border-[#E8DFD1] bg-[#131313] hover:border-[#4C7DFF]/50'
                    }`}
                  >
                    <span className={`mb-2 flex h-9 w-9 items-center justify-center rounded-xl ${
                      role === 'customer'
                        ? 'bg-[#4C7DFF] text-white'
                        : 'bg-[#DBE1FF] text-[#0B51D3]'
                    }`}>
                      <Ticket size={18} />
                    </span>
                    <span className="block text-sm font-extrabold text-[#F7F7F4]">
                      Discover
                    </span>
                    <span className="mt-1 block text-[11px] text-[#A3A3A0]">
                      Find your next event
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setRole('organizer')}
                    className={`rounded-2xl border-2 p-4 text-left transition-all ${
                      role === 'organizer'
                        ? 'border-[#FF5A4E] bg-[#FFF0ED]'
                        : 'border-[#E8DFD1] bg-[#131313] hover:border-[#FF5A4E]/50'
                    }`}
                  >
                    <span className={`mb-2 flex h-9 w-9 items-center justify-center rounded-xl ${
                      role === 'organizer'
                        ? 'bg-[#D7FF00] text-[#050505] text-white'
                        : 'bg-[#FFDAD6] text-[#B52420]'
                    }`}>
                      <Sparkles size={18} />
                    </span>
                    <span className="block text-sm font-extrabold text-[#F7F7F4]">
                      Organize
                    </span>
                    <span className="mt-1 block text-[11px] text-[#A3A3A0]">
                      Bring people together
                    </span>
                  </button>
                </div>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">

              <div>
                <label
                  htmlFor="spotly-auth-email"
                  className="mb-2 block text-[10px] font-extrabold uppercase tracking-[0.12em] text-[#5A403D]"
                >
                  Email address
                </label>

                <div className="group relative rounded-2xl bg-[#FAF3E7] transition-all focus-within:bg-[#131313] focus-within:ring-2 focus-within:ring-[#4C7DFF]/30">
                  <Mail className="absolute left-4 top-1/2 -translate-y-1/2 text-[#A3A3A0] transition-colors group-focus-within:text-[#4C7DFF]" size={19} />

                  <input
                    id="spotly-auth-email"
                    type="email"
                    autoComplete="email"
                    required
                    maxLength={254}
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-2xl bg-transparent py-4 pl-12 pr-4 text-sm text-[#F7F7F4] outline-none placeholder:text-[#A9958C]"
                  />
                </div>
              </div>

              <div>
                <div className="mb-2 flex items-center justify-between">
                  <label
                    htmlFor="spotly-auth-password"
                    className="block text-[10px] font-extrabold uppercase tracking-[0.12em] text-[#5A403D]"
                  >
                    Password
                  </label>

                  {isRegister && (
                    <span className="text-[10px] font-medium text-[#A3A3A0]">
                      At least 8 characters
                    </span>
                  )}
                </div>

                <div className="group relative rounded-2xl bg-[#FAF3E7] transition-all focus-within:bg-[#131313] focus-within:ring-2 focus-within:ring-[#4C7DFF]/30">
                  <LockKeyhole className="absolute left-4 top-1/2 -translate-y-1/2 text-[#A3A3A0] transition-colors group-focus-within:text-[#4C7DFF]" size={19} />

                  <input
                    id="spotly-auth-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={isRegister ? 'new-password' : 'current-password'}
                    required
                    minLength={8}
                    maxLength={72}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="Enter your password"
                    className="w-full rounded-2xl bg-transparent py-4 pl-12 pr-12 text-sm text-[#F7F7F4] outline-none placeholder:text-[#A9958C]"
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-4 top-1/2 -translate-y-1/2 rounded-lg p-1 text-[#A3A3A0] transition hover:text-[#B52420]"
                  >
                    {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                  </button>
                </div>
              </div>

              {error && (
                <div
                  role="alert"
                  className="rounded-2xl border border-[#FFB4AB] bg-[#FFDAD6]/50 px-4 py-3 text-sm leading-6 text-[#93000A]"
                >
                  {error}
                </div>
              )}

              <div className="flex items-start gap-3 rounded-2xl bg-[#F4EDE1] p-4">
                <ShieldCheck className="mt-0.5 shrink-0 text-[#0B51D3]" size={19} />
                <p className="text-xs leading-5 text-[#A3A3A0]">
                  Your account is protected. Your selected role determines
                  which Spotly features you can access.
                </p>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="group flex w-full items-center justify-center gap-3 rounded-full bg-[#D7FF00] text-[#050505] px-6 py-4 text-sm font-extrabold text-white shadow-[0_6px_16px_rgba(181,36,32,0.18)] transition-all duration-200 hover:-translate-y-1 hover:bg-[#B52420] hover:shadow-[0_12px_24px_rgba(181,36,32,0.22)] active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading
                  ? 'Please wait...'
                  : isRegister
                    ? 'Create my account'
                    : 'Log in to Spotly'}

                {!loading && (
                  <ArrowRight className="transition-transform group-hover:translate-x-1" size={18} />
                )}
              </button>
            </form>

            <div className="mt-7 flex items-center justify-center gap-5 border-t border-[#E8DFD1] pt-6 text-[10px] font-semibold text-[#A3A3A0]">
              <span className="flex items-center gap-1.5">
                <Ticket size={14} />
                Discover
              </span>
              <span className="flex items-center gap-1.5">
                <MapPin size={14} />
                Experience
              </span>
              <span className="flex items-center gap-1.5">
                <CalendarDays size={14} />
                Remember
              </span>
            </div>

          </div>
        </section>
      </div>
    </main>
  )
}