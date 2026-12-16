import {ShieldCheck} from 'lucide-react';
import {FormEvent, useEffect, useState} from 'react';
import {Link, useNavigate} from 'react-router-dom';
import {useAuth, UserProfile} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

export function SetupAdminPage() {
  const {setAuthenticatedSession} = useAuth();
  const navigate = useNavigate();
  const [checking, setChecking] = useState(true);
  const [allowed, setAllowed] = useState(false);
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    mobile: '',
    designation: 'District Nodal Officer',
    department: 'Revenue Administration, Kanniyakumari',
    password: '',
  });
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .get<{needs_initial_admin: boolean}>('/api/auth/bootstrap-status')
      .then((res) => {
        if (!active) return;
        if (!res.data?.needs_initial_admin) {
          navigate('/login', {replace: true});
          return;
        }
        setAllowed(true);
      })
      .catch(() => {
        if (active) setError('Unable to verify administrator bootstrap status.');
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [navigate]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await api.post<{access_token: string; user: UserProfile}>('/api/auth/bootstrap-admin', form);
      setAuthenticatedSession(res.data.access_token, res.data.user);
      navigate('/admin/dashboard', {replace: true});
    } catch (err) {
      setError(extractApiError(err, 'Failed to initialize administrator account.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (checking) {
    return (
      <div className="mx-auto max-w-md px-6 py-20 text-center text-sm text-[#465B4C]">
        Checking system initialization status...
      </div>
    );
  }

  if (!allowed) {
    return (
      <div className="mx-auto max-w-md px-6 py-16">
        <div className="tg-surface-card p-6 space-y-4 text-center">
          <p className="text-sm font-semibold text-red-700">{error || 'Administrator already configured.'}</p>
          <Link to="/login" className="tg-btn-primary">Return to Sign In</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-lg px-4 sm:px-6 py-12">
      <div className="tg-surface-card p-6 sm:p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#14532D]">
            <ShieldCheck className="h-4 w-4" /> One-Time System Initialization
          </div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">Initialize District Administrator</h1>
          <p className="text-sm text-[#465B4C]">
            Create the primary District Administrator account for Padmanabhapuram Sub-Division. Once created, this route
            is permanently locked.
          </p>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">Administrator Full Name</label>
            <input
              type="text"
              required
              minLength={2}
              value={form.full_name}
              onChange={(e) => setForm({...form, full_name: e.target.value})}
              className="tg-input"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">Official Email</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({...form, email: e.target.value})}
                className="tg-input"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">Mobile Number</label>
              <input
                type="tel"
                required
                minLength={8}
                value={form.mobile}
                onChange={(e) => setForm({...form, mobile: e.target.value})}
                className="tg-input"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">Designation</label>
              <input
                type="text"
                value={form.designation}
                onChange={(e) => setForm({...form, designation: e.target.value})}
                className="tg-input"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">Department</label>
              <input
                type="text"
                value={form.department}
                onChange={(e) => setForm({...form, department: e.target.value})}
                className="tg-input"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Password (minimum 8 characters)
            </label>
            <input
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({...form, password: e.target.value})}
              className="tg-input"
            />
          </div>
          <button type="submit" disabled={submitting} className="tg-btn-primary w-full py-2.5">
            {submitting ? 'Creating Administrator...' : 'Create Initial Administrator'}
          </button>
        </form>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [emailWarning, setEmailWarning] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    setEmailWarning('');
    setSubmitting(true);
    try {
      const res = await api.post('/api/auth/forgot-password', {email});
      setMessage(res.data.message);
      if (res.data.email_provider_configured === false) {
        setEmailWarning(
          'SMTP email delivery is currently NOT CONFIGURED on this server; contact District Admin if email delivery is needed.'
        );
      }
    } catch (err) {
      setError(extractApiError(err, 'Unable to process password reset request right now.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 sm:px-6 py-14">
      <div className="tg-surface-card p-6 sm:p-8 space-y-5">
        <h1 className="font-display text-2xl font-bold text-[#112217]">Forgot Password</h1>
        <p className="text-sm text-[#465B4C]">
          Enter your registered email address to request a password reset token.
        </p>
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>
        )}
        {message && (
          <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] p-3 text-xs text-[#14532D]">
            {message}
          </div>
        )}
        {emailWarning && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            {emailWarning}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="tg-input"
          />
          <button type="submit" disabled={submitting} className="tg-btn-primary w-full py-2.5">
            {submitting ? 'Submitting...' : 'Request Reset Link'}
          </button>
        </form>
        <div className="flex justify-between text-xs text-[#465B4C]">
          <Link to="/login" className="font-semibold text-[#14532D] hover:underline">Back to Sign In</Link>
          <Link to="/reset-password" className="font-semibold text-[#14532D] hover:underline">Have a reset token?</Link>
        </div>
      </div>
    </div>
  );
}

export function ResetPasswordPage() {
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setStatusMsg('');
    setSubmitting(true);
    try {
      const res = await api.post('/api/auth/reset-password', {token, new_password: newPassword});
      setStatusMsg(res.data.message);
      setToken('');
      setNewPassword('');
    } catch (err) {
      setError(extractApiError(err, 'Invalid or expired reset token.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 sm:px-6 py-14">
      <div className="tg-surface-card p-6 sm:p-8 space-y-5">
        <h1 className="font-display text-2xl font-bold text-[#112217]">Reset Password</h1>
        {statusMsg && <div className="rounded-lg bg-[#F5F7F4] p-3 text-xs text-[#14532D]">{statusMsg}</div>}
        {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}
        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste reset token"
            className="tg-input font-mono"
          />
          <input
            type="password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="New password (min 8 chars)"
            className="tg-input"
          />
          <button type="submit" disabled={submitting} className="tg-btn-primary w-full py-2.5">
            {submitting ? 'Updating...' : 'Update Password'}
          </button>
        </form>
        <div className="text-xs text-[#465B4C]">
          <Link to="/login" className="font-semibold text-[#14532D] hover:underline">Return to Sign In</Link>
        </div>
      </div>
    </div>
  );
}

export function UnauthorizedPage() {
  return (
    <div className="mx-auto max-w-lg px-6 py-20 text-center space-y-4">
      <h1 className="font-display text-2xl font-bold text-[#B91C1C]">Unauthorized Access</h1>
      <p className="text-sm text-[#465B4C]">
        Your account role does not have permission to view this restricted administrative or officer module.
      </p>
      <Link to="/login" className="tg-btn-primary">
        Return to Sign In
      </Link>
    </div>
  );
}

export function LogoutPage() {
  const {user, logout} = useAuth();
  useEffect(() => {
    if (user) {
      void logout();
    }
  }, [user, logout]);

  return (
    <div className="mx-auto max-w-lg px-6 py-20 text-center space-y-4">
      <h1 className="font-display text-2xl font-bold text-[#14532D]">Signed Out Safely</h1>
      <p className="text-sm text-[#465B4C]">
        Your TREE GUARD session has been terminated and cleared.
      </p>
      <Link to="/login" className="tg-btn-primary">
        Sign In Again
      </Link>
    </div>
  );
}
