import {
  Activity,
  Bell,
  Camera,
  CheckCheck,
  CheckSquare,
  ClipboardCheck,
  FileCheck2,
  FilePlus2,
  FileSpreadsheet,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  Menu,
  Satellite,
  Settings,
  Shield,
  Sprout,
  Trees,
  User as UserIcon,
  Users,
  X,
} from 'lucide-react';
import {useMemo, useState} from 'react';
import {Link, NavLink, Outlet, useNavigate} from 'react-router-dom';
import {RoleCode, useAuth} from '../contexts/AuthContext';
import {OfflineBanner} from '../components/OfflineBanner';
import {PWAInstallButton} from '../components/PWAInstallButton';

interface NavEntry {
  to: string;
  label: string;
  icon: React.ComponentType<{className?: string}>;
  end?: boolean;
}

const ROLE_META: Record<
  RoleCode,
  {title: string; subtitle: string; badge: string; nav: NavEntry[]; profilePath: string; notificationsPath: string}
> = {
  CITIZEN: {
    title: 'Citizen Tree Service Portal',
    subtitle: 'Applicant Self-Service Desk',
    badge: 'APPLICANT',
    profilePath: '/citizen/profile',
    notificationsPath: '/citizen/notifications',
    nav: [
      {to: '/citizen/dashboard', label: 'My Dashboard', icon: LayoutDashboard, end: true},
      {to: '/citizen/apply', label: 'New Application', icon: FilePlus2},
      {to: '/citizen/removals', label: 'Removal Compliance', icon: FileCheck2},
      {to: '/citizen/plantations', label: 'Plantation Tracking', icon: Sprout},
      {to: '/citizen/map', label: 'GIS Cadastral Map', icon: MapIcon},
      {to: '/citizen/notifications', label: 'Notifications', icon: Bell},
      {to: '/citizen/profile', label: 'My Profile', icon: UserIcon},
    ],
  },
  VAO: {
    title: 'Village Administrative Officer Desk',
    subtitle: 'Revenue Land & Survey Verification',
    badge: 'VAO DESK',
    profilePath: '/vao/profile',
    notificationsPath: '/vao/notifications',
    nav: [
      {to: '/vao/dashboard', label: 'Verification Queue', icon: ClipboardCheck, end: true},
      {to: '/vao/map', label: 'Jurisdiction GIS Map', icon: MapIcon},
      {to: '/vao/notifications', label: 'Notifications', icon: Bell},
      {to: '/vao/profile', label: 'Officer Profile', icon: UserIcon},
    ],
  },
  TAHSILDAR: {
    title: 'Tahsildar Review & Delegated Portal',
    subtitle: 'Taluk Revenue Scrutiny Desk',
    badge: 'TAHSILDAR',
    profilePath: '/tahsildar/profile',
    notificationsPath: '/tahsildar/notifications',
    nav: [
      {to: '/tahsildar/dashboard', label: 'Taluk Review Queue', icon: CheckSquare, end: true},
      {to: '/tahsildar/map', label: 'Taluk GIS Map', icon: MapIcon},
      {to: '/tahsildar/notifications', label: 'Notifications', icon: Bell},
      {to: '/tahsildar/profile', label: 'Officer Profile', icon: UserIcon},
    ],
  },
  FOREST_OFFICER: {
    title: 'Forest Officer Field & Compliance Portal',
    subtitle: 'Inspection, AI & Canopy Monitoring',
    badge: 'FOREST OFFICER',
    profilePath: '/forest/profile',
    notificationsPath: '/forest/notifications',
    nav: [
      {to: '/forest/dashboard', label: 'Officer Overview', icon: LayoutDashboard, end: true},
      {to: '/forest/inspections', label: 'Field Inspections', icon: ClipboardCheck},
      {to: '/forest/ai', label: 'AI Visual Assessment', icon: Camera},
      {to: '/forest/removals', label: 'Removal Verification', icon: FileCheck2},
      {to: '/forest/plantations', label: 'Plantation Audit', icon: Sprout},
      {to: '/forest/satellite', label: 'Satellite Monitoring', icon: Satellite},
      {to: '/forest/map', label: 'Forest GIS Map', icon: MapIcon},
      {to: '/forest/notifications', label: 'Notifications', icon: Bell},
      {to: '/forest/profile', label: 'Officer Profile', icon: UserIcon},
    ],
  },
  SUB_COLLECTOR: {
    title: 'Sub-Collector Competent Authority',
    subtitle: 'Padmanabhapuram Division Approval Workbench',
    badge: 'SUB-COLLECTOR',
    profilePath: '/authority/profile',
    notificationsPath: '/authority/notifications',
    nav: [
      {to: '/authority/dashboard', label: 'Approval Workbench', icon: Shield, end: true},
      {to: '/authority/inspections', label: 'Field Reports', icon: ClipboardCheck},
      {to: '/authority/ai', label: 'AI Advisory Desk', icon: Camera},
      {to: '/authority/compliance', label: 'Compliance & Saplings', icon: Sprout},
      {to: '/authority/map', label: 'Divisional GIS Map', icon: MapIcon},
      {to: '/authority/reports', label: 'Statutory Reports', icon: FileSpreadsheet},
      {to: '/authority/notifications', label: 'Notifications', icon: Bell},
      {to: '/authority/profile', label: 'Officer Profile', icon: UserIcon},
    ],
  },
  ADMIN: {
    title: 'District Administration Command',
    subtitle: 'System Governance, Rules & Integration Health',
    badge: 'DISTRICT ADMIN',
    profilePath: '/admin/profile',
    notificationsPath: '/admin/notifications',
    nav: [
      {to: '/admin/dashboard', label: 'Command Overview', icon: LayoutDashboard, end: true},
      {to: '/admin/applications', label: 'All Applications', icon: FileCheck2},
      {to: '/admin/users', label: 'Users & Officers', icon: Users},
      {to: '/admin/workflows', label: 'Workflow Rules', icon: GitBranch},
      {to: '/admin/gis', label: 'GIS Cadastral Layers', icon: MapIcon},
      {to: '/admin/removals', label: 'Removal Oversight', icon: CheckSquare},
      {to: '/admin/plantations', label: 'Plantation Oversight', icon: Sprout},
      {to: '/admin/satellite', label: 'Satellite Watch', icon: Satellite},
      {to: '/admin/reports', label: 'Reports & Export', icon: FileSpreadsheet},
      {to: '/admin/integrations', label: 'Integration Health', icon: Activity},
      {to: '/admin/audit', label: 'Audit Logs', icon: History},
      {to: '/admin/notifications', label: 'Notifications', icon: Bell},
      {to: '/admin/profile', label: 'Admin Profile', icon: Settings},
    ],
  },
};

export function DashboardLayout({role}: {role: RoleCode}) {
  const {user, notifications, unreadCount, wsStatus, logout, markNotificationRead, markAllNotificationsRead} = useAuth();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const meta = ROLE_META[role] || ROLE_META.CITIZEN;
  const recentNotifications = useMemo(() => notifications.slice(0, 6), [notifications]);

  const handleSignOut = async () => {
    setProfileOpen(false);
    await logout();
    navigate('/login');
  };

  const renderNavContent = (onNavigate?: () => void) => (
    <div className="flex h-full flex-col justify-between">
      <div className="space-y-6">
        <Link to="/" className="flex items-center gap-2.5" onClick={onNavigate}>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#14532D] text-white">
            <Trees className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <span className="font-display text-base font-bold text-[#112217] block leading-tight">TREE GUARD</span>
            <span className="block text-[10px] font-semibold uppercase tracking-wider text-[#14532D]">
              {meta.badge}
            </span>
          </div>
        </Link>

        <nav className="space-y-1 text-sm font-medium" aria-label="Portal sidebar">
          {meta.nav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={onNavigate}
                className={({isActive}) =>
                  `flex items-center justify-between gap-2.5 rounded-lg px-3 py-2 transition-colors ${
                    isActive
                      ? 'bg-[#14532D] text-white font-semibold shadow-xs'
                      : 'text-[#374B3C] hover:bg-[#F5F7F4] hover:text-[#112217]'
                  }`
                }
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.to === meta.notificationsPath && unreadCount > 0 && (
                  <span className="rounded-sm bg-emerald-600 px-1.5 py-0.5 text-[10px] font-semibold text-white tabular-nums">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-[#D9E2D9] pt-4 space-y-2">
        <div className="px-2 py-1 text-[11px] text-[#465B4C]">
          <p className="font-semibold text-[#112217] truncate">{user?.full_name}</p>
          <p className="truncate">{user?.designation || role.replace(/_/g, ' ')}</p>
        </div>
        <button
          type="button"
          onClick={handleSignOut}
          className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 transition-colors"
        >
          <LogOut className="h-4 w-4" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F5F7F4]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-[#D9E2D9] bg-white p-5 flex-col">
        {renderNavContent()}
      </aside>

      {/* Mobile Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/40" onClick={() => setDrawerOpen(false)} />
          <aside className="relative z-10 w-72 max-w-[85vw] bg-white p-5 border-r border-[#D9E2D9] shadow-xl overflow-y-auto">
            <div className="flex justify-end mb-2">
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="rounded-md p-1.5 text-[#465B4C] hover:bg-[#F5F7F4]"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNavContent(() => setDrawerOpen(false))}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 border-b border-[#D9E2D9] bg-white/95 backdrop-blur-md px-4 sm:px-6 lg:px-8 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="lg:hidden rounded-md border border-[#D9E2D9] p-2 text-[#112217] hover:bg-[#F5F7F4]"
              aria-label="Open sidebar menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="font-display text-sm sm:text-base font-bold text-[#112217] truncate">
                {meta.title}
              </h1>
              <p className="hidden sm:block text-xs text-[#465B4C] truncate">
                {meta.subtitle} — Padmanabhapuram, Kanniyakumari
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <PWAInstallButton />

            <div
              className="hidden sm:flex items-center gap-1.5 rounded-md border border-[#D9E2D9] bg-[#F5F7F4] px-2.5 py-1.5 text-[11px] font-medium text-[#374B3C]"
              title="Real-time WebSocket stream status"
            >
              <span
                className={`h-2 w-2 rounded-xs ${
                  wsStatus === 'connected'
                    ? 'bg-emerald-600'
                    : wsStatus === 'connecting'
                      ? 'bg-amber-500'
                      : 'bg-slate-400'
                }`}
              />
              <span>
                {wsStatus === 'connected' ? 'Live Sync' : wsStatus === 'connecting' ? 'Connecting' : 'Offline'}
              </span>
            </div>

            {/* Notification Bell Popover */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setProfileOpen(false);
                }}
                className="relative inline-flex items-center justify-center rounded-lg border border-[#D9E2D9] bg-white p-2 text-[#374B3C] hover:border-[#14532D] hover:text-[#14532D]"
                aria-label="Toggle notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 rounded-xs bg-red-600 px-1 text-[10px] font-bold text-white tabular-nums leading-tight">
                    {unreadCount > 9 ? '9+' : unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-xl border border-[#D9E2D9] bg-white shadow-lg z-40 overflow-hidden">
                  <div className="flex items-center justify-between border-b border-[#D9E2D9] px-4 py-2.5 bg-[#F5F7F4]">
                    <span className="text-xs font-bold text-[#112217]">Recent Alerts</span>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={() => markAllNotificationsRead()}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#14532D] hover:underline"
                      >
                        <CheckCheck className="h-3 w-3" /> Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-[#EEF3EE]">
                    {recentNotifications.length === 0 ? (
                      <div className="px-4 py-6 text-center text-xs text-[#465B4C]">
                        No notifications recorded yet.
                      </div>
                    ) : (
                      recentNotifications.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => {
                            if (!n.is_read) void markNotificationRead(n.id);
                          }}
                          className={`w-full text-left px-4 py-2.5 hover:bg-[#F5F7F4] transition-colors ${
                            n.is_read ? 'opacity-75' : 'bg-emerald-50/40'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-[#112217] truncate">{n.title}</span>
                            {!n.is_read && <span className="h-2 w-2 shrink-0 rounded-xs bg-[#14532D]" />}
                          </div>
                          <p className="mt-0.5 text-[11px] text-[#465B4C] line-clamp-2">{n.message}</p>
                        </button>
                      ))
                    )}
                  </div>
                  <Link
                    to={meta.notificationsPath}
                    onClick={() => setNotifOpen(false)}
                    className="block border-t border-[#D9E2D9] bg-[#F5F7F4] px-4 py-2 text-center text-xs font-semibold text-[#14532D] hover:bg-[#EBF2EB]"
                  >
                    Open All Notifications
                  </Link>
                </div>
              )}
            </div>

            {/* Profile Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen((v) => !v);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-[#D9E2D9] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#112217] hover:border-[#14532D]"
                aria-label="Open profile menu"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#14532D]/10 text-[#14532D] font-bold">
                  {(user?.full_name || 'U').slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden md:inline max-w-28 truncate">{user?.full_name || 'Account'}</span>
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-xl border border-[#D9E2D9] bg-white shadow-lg z-40 py-1.5">
                  <div className="px-3.5 py-2 border-b border-[#EEF3EE]">
                    <p className="text-xs font-bold text-[#112217] truncate">{user?.full_name}</p>
                    <p className="text-[11px] text-[#465B4C] truncate">{user?.email}</p>
                  </div>
                  <Link
                    to={meta.profilePath}
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 px-3.5 py-2 text-xs font-medium text-[#112217] hover:bg-[#F5F7F4]"
                  >
                    <UserIcon className="h-3.5 w-3.5 text-[#14532D]" /> Profile & Security
                  </Link>
                  <button
                    type="button"
                    onClick={handleSignOut}
                    className="flex w-full items-center gap-2 px-3.5 py-2 text-xs font-semibold text-red-700 hover:bg-red-50"
                  >
                    <LogOut className="h-3.5 w-3.5" /> Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>

      <OfflineBanner />
    </div>
  );
}
