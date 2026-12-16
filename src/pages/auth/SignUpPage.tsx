import {UserPlus} from 'lucide-react';
import {FormEvent, useEffect, useState} from 'react';
import {Link, useNavigate} from 'react-router-dom';
import {useAuth} from '../../contexts/AuthContext';
import {extractApiError} from '../../services/api';

export function SignUpPage() {
  const {registerCitizen} = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    mobile: '',
    address: '',
    password: '',
  });
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setError('');
    setSuccessMessage('');
  }, []);

  const clearMessages = () => {
    if (error) setError('');
    if (successMessage) setSuccessMessage('');
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMessage('');

    const fullName = form.full_name.trim();
    const email = form.email.trim().toLowerCase();
    const compactMobile = form.mobile.trim().replace(/[\s\-().]+/g, '');
    const address = form.address.trim();

    if (fullName.length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (!/^\+?\d{8,15}$/.test(compactMobile)) {
      setError('Mobile number must contain 8 to 15 digits (optional leading +).');
      return;
    }
    if (!form.password.trim() || form.password.length < 8) {
      setError('Password must be at least 8 non-space characters.');
      return;
    }
    if (new TextEncoder().encode(form.password).length > 72) {
      setError('Password must not exceed 72 bytes.');
      return;
    }

    setSubmitting(true);
    try {
      await registerCitizen({
        full_name: fullName,
        email,
        mobile: compactMobile,
        password: form.password,
        ...(address ? {address} : {}),
      });
      setSuccessMessage('Citizen account registered successfully! Redirecting to sign in...');
      setTimeout(() => {
        navigate('/login');
      }, 1200);
    } catch (err) {
      setError(extractApiError(err, 'Registration failed. Check your details and try again.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg px-4 sm:px-6 py-12">
      <div className="tg-surface-card p-6 sm:p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#14532D]">
            <UserPlus className="h-3.5 w-3.5" /> Public Applicant Registration
          </div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">Create Citizen Account</h1>
          <p className="text-sm text-[#465B4C]">
            Register as a landowner or institutional applicant. Official VAO, Tahsildar, Forest Officer, and
            Sub-Collector accounts are issued exclusively by District Administrators.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800"
          >
            {error}
          </div>
        )}

        {successMessage && (
          <div
            role="alert"
            className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800"
          >
            {successMessage}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <div>
            <label htmlFor="signup-name" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Full Name
            </label>
            <input
              id="signup-name"
              type="text"
              required
              minLength={2}
              autoComplete="name"
              value={form.full_name}
              onChange={(e) => {
                setForm({...form, full_name: e.target.value});
                clearMessages();
              }}
              placeholder="e.g. Rajesh Kumar S."
              className="tg-input"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="signup-email" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
                Email Address
              </label>
              <input
                id="signup-email"
                type="email"
                required
                autoComplete="email"
                value={form.email}
                onChange={(e) => {
                  setForm({...form, email: e.target.value});
                  clearMessages();
                }}
                placeholder="name@example.com"
                className="tg-input"
              />
            </div>
            <div>
              <label htmlFor="signup-mobile" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
                Mobile Number
              </label>
              <input
                id="signup-mobile"
                type="tel"
                required
                minLength={8}
                autoComplete="tel"
                value={form.mobile}
                onChange={(e) => {
                  setForm({...form, mobile: e.target.value});
                  clearMessages();
                }}
                placeholder="9842100001"
                className="tg-input"
              />
            </div>
          </div>
          <div>
            <label htmlFor="signup-address" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Residential / Institutional Address
            </label>
            <input
              id="signup-address"
              type="text"
              autoComplete="street-address"
              value={form.address}
              onChange={(e) => {
                setForm({...form, address: e.target.value});
                clearMessages();
              }}
              placeholder="Village, Taluk, Kanniyakumari District"
              className="tg-input"
            />
          </div>
          <div>
            <label htmlFor="signup-password" className="block text-xs font-semibold text-[#374B3C] mb-1.5">
              Password (minimum 8 characters)
            </label>
            <input
              id="signup-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => {
                setForm({...form, password: e.target.value});
                clearMessages();
              }}
              className="tg-input"
            />
          </div>

          <button type="submit" disabled={submitting} className="tg-btn-primary w-full py-2.5">
            {submitting ? 'Creating Citizen Account...' : 'Register Citizen Account'}
          </button>
        </form>

        <p className="text-xs text-[#465B4C]">
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-[#14532D] hover:underline">
            Sign In
          </Link>
        </p>
      </div>
    </div>
  );
}
