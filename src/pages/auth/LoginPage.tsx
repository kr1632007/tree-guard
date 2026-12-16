import {Eye, EyeOff, Lock, ShieldCheck, Trees} from 'lucide-react';
import {FormEvent, useEffect, useState} from 'react';
import {Link, useNavigate} from 'react-router-dom';
import {getDashboardRouteForRole, useAuth} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

export function LoginPage() {
  const {login, user} = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [needsInitialAdmin, setNeedsInitialAdmin] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setError('');
  }, []);

  useEffect(() => {
    if (user) {
      navigate(getDashboardRouteForRole(user.roles), {replace: true});
    }
  }, [user, navigate]);

  useEffect(() => {
    let active = true;
    api
      .get<{needs_initial_admin: boolean}>('/api/auth/bootstrap-status')
      .then((res) => {
        if (active) setNeedsInitialAdmin(Boolean(res.data?.needs_initial_admin));
      })
      .catch(() => {
        // ignore check errors
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const signedUser = await login(identifier.trim(), password, rememberMe);
      navigate(getDashboardRouteForRole(signedUser.roles));
    } catch (err) {
      setError(extractApiError(err, 'Sign in failed. Verify your email/mobile and password.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 py-12 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
      <div className="lg:col-span-7 tg-surface-card p-6 sm:p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#14532D]">
            <Lock className="h-3.5 w-3.5" /> Authenticated Portal Gateway
          </div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">Sign In to TREE GUARD</h1>
          <p className="text-sm text-[#465B4C]">
            Citizens, Village Administrative Officers, Tahsildars, Forest Officers, Sub-Collectors, and Administrators
            authenticate here.
          </p>
        </div>

        {needsInitialAdmin && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 space-y-2 text-xs text-amber-950">
            <p className="font-bold">Initial District Administrator Setup Required</p>
            <p>
              No District Administrator account has been initialized yet. Complete the one-time system setup before
              provisioning official role accounts.
            </p>
            <Link
              to="/setup-admin"
              className="inline-flex items-center gap-1.5 font-bold text-[#14532D] hover:underline"
            >
              Initialize First Administrator Account →
            </Link>
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-identifier" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Registered Email or Mobile Number
            </label>
            <input
              id="login-identifier"
              type="text"
              required
              autoComplete="username"
              value={identifier}
              onChange={(e) => {
                setIdentifier(e.target.value);
                if (error) setError('');
              }}
              placeholder="Enter email or 10-digit mobile"
              className="tg-input"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Password
            </label>
            <div className="relative">
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (error) setError('');
                }}
                placeholder="Enter your password"
                className="tg-input pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-[#465B4C] hover:text-[#112217]"
                aria-label="Toggle password visibility"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between text-xs">
            <label className="inline-flex items-center gap-2 text-[#465B4C]">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="rounded border-[#C9D6C9] text-[#14532D] focus:ring-[#14532D]"
              />
              Keep session active
            </label>
            <Link to="/forgot-password" className="font-semibold text-[#14532D] hover:underline">
              Forgot password?
            </Link>
          </div>

          <button type="submit" disabled={submitting} className="tg-btn-primary w-full py-2.5">
            {submitting ? 'Verifying Credentials...' : 'Sign In'}
          </button>
        </form>

        <div className="border-t border-[#D9E2D9] pt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-[#465B4C]">
          <span>New landowner or institutional applicant?</span>
          <Link to="/signup" className="font-semibold text-[#14532D] hover:underline">
            Create Citizen Account →
          </Link>
        </div>
      </div>

      <div className="lg:col-span-5 tg-surface-card p-6 space-y-5 bg-white">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-display text-sm font-bold text-[#112217]">Role &amp; Access Governance</h2>
            <p className="text-[11px] text-[#465B4C]">Kanniyakumari District Administration</p>
          </div>
        </div>

        <ul className="space-y-3 text-xs text-[#465B4C]">
          <li className="flex items-start gap-2.5">
            <Trees className="h-4 w-4 text-[#14532D] shrink-0 mt-0.5" />
            <span>
              <strong>Citizen Self-Registration:</strong> Landowners and institutions can register directly to file
              and track tree-cutting applications.
            </span>
          </li>
          <li className="flex items-start gap-2.5">
            <ShieldCheck className="h-4 w-4 text-[#14532D] shrink-0 mt-0.5" />
            <span>
              <strong>Officer Account Issuance:</strong> VAO, Tahsildar, Forest Officer, and Sub-Collector credentials
              are issued strictly by an authorized District Administrator.
            </span>
          </li>
        </ul>

        <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] p-4 text-xs text-[#465B4C] space-y-1">
          <p className="font-semibold text-[#112217]">Need Application Status Only?</p>
          <p>Use public tracking without signing in.</p>
          <Link to="/track" className="inline-block pt-1 font-semibold text-[#14532D] hover:underline">
            Go to Public Status Tracking →
          </Link>
        </div>
      </div>
    </div>
  );
}
