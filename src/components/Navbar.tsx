import {ArrowRight, Menu, Trees, User, X} from 'lucide-react';
import {useState} from 'react';
import {Link, NavLink} from 'react-router-dom';
import {getDashboardRouteForRole, useAuth} from '../contexts/AuthContext';

export function Navbar() {
  const {user} = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = [
    {to: '/', label: 'Home', end: true},
    {to: '/about', label: 'About'},
    {to: '/map', label: 'GIS Map'},
    {to: '/track', label: 'Track Application'},
    {to: '/reports', label: 'Public Reports'},
  ];

  const portalRoute = user ? getDashboardRouteForRole(user.roles) : '/login';

  return (
    <header className="sticky top-0 z-50 border-b border-[#D9E2D9] bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 py-3">
        <Link to="/" className="flex items-center gap-3 min-w-0">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#14532D] text-white shadow-xs">
            <Trees className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <span className="font-display text-base sm:text-lg font-bold tracking-tight text-[#112217] block leading-tight">
              TREE GUARD
            </span>
            <span className="block truncate text-[11px] font-medium text-[#465B4C]">
              Sub-Collectorate, Padmanabhapuram
            </span>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-1" aria-label="Public navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({isActive}) =>
                `rounded-md px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap ${
                  isActive
                    ? 'bg-[#14532D]/10 text-[#14532D] font-semibold'
                    : 'text-[#374B3C] hover:text-[#14532D] hover:bg-[#F5F7F4]'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="hidden sm:flex items-center gap-2.5 shrink-0">
          {user ? (
            <Link
              to={portalRoute}
              className="tg-btn-primary text-xs px-3.5 py-2 whitespace-nowrap"
            >
              <User className="h-3.5 w-3.5" />
              Open Portal
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          ) : (
            <>
              <Link
                to="/signup"
                className="tg-btn-secondary text-xs px-3.5 py-2 whitespace-nowrap"
              >
                Citizen Register
              </Link>
              <Link
                to="/login"
                className="tg-btn-primary text-xs px-4 py-2 whitespace-nowrap"
              >
                <User className="h-3.5 w-3.5" />
                Sign In
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          className="lg:hidden inline-flex items-center justify-center rounded-md border border-[#D9E2D9] p-2 text-[#112217] hover:bg-[#F5F7F4]"
          aria-label="Toggle navigation menu"
          aria-expanded={mobileOpen}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="lg:hidden border-t border-[#D9E2D9] bg-white px-4 py-4 space-y-2">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({isActive}) =>
                `block rounded-md px-3 py-2 text-sm font-medium ${
                  isActive ? 'bg-[#14532D]/10 text-[#14532D] font-semibold' : 'text-[#374B3C]'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
          <div className="pt-2 border-t border-[#D9E2D9] flex flex-wrap gap-2">
            {user ? (
              <Link
                to={portalRoute}
                onClick={() => setMobileOpen(false)}
                className="tg-btn-primary w-full text-xs"
              >
                Open My Portal
              </Link>
            ) : (
              <>
                <Link
                  to="/signup"
                  onClick={() => setMobileOpen(false)}
                  className="tg-btn-secondary flex-1 text-xs"
                >
                  Citizen Register
                </Link>
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="tg-btn-primary flex-1 text-xs"
                >
                  Sign In
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
