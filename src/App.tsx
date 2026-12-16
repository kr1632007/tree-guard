import {BrowserRouter, Navigate, Route, Routes} from 'react-router-dom';
import {GisTreeMap} from './components/GisTreeMap';
import {AuthProvider, RoleCode, useAuth} from './contexts/AuthContext';
import {ModeProvider} from './contexts/ModeContext';
import {DashboardLayout} from './layouts/DashboardLayout';
import {PublicLayout} from './layouts/PublicLayout';
import {AdminDashboard} from './pages/admin/AdminDashboard';
import {IntegrationHealthPage} from './pages/admin/IntegrationHealthPage';
import {
  AdminAllApplicationsPage,
  AdminAuditLogsPage,
  AdminGisManagePage,
  AdminUsersPage,
  AdminWorkflowsPage,
} from './pages/admin/AdminManagePages';
import {
  ForgotPasswordPage,
  LogoutPage,
  ResetPasswordPage,
  SetupAdminPage,
  UnauthorizedPage,
} from './pages/auth/AuthUtilityPages';
import {LoginPage} from './pages/auth/LoginPage';
import {SignUpPage} from './pages/auth/SignUpPage';
import {AuthorityDashboard} from './pages/authority/AuthorityDashboard';
import {CitizenDashboard} from './pages/citizen/CitizenDashboard';
import {NewApplicationWizard} from './pages/citizen/NewApplicationWizard';
import {FieldInspectionPage} from './pages/forest/FieldInspectionPage';
import {ForestDashboard} from './pages/forest/ForestDashboard';
import {TahsildarDashboard} from './pages/officials/TahsildarDashboard';
import {VaoDashboard} from './pages/officials/VaoDashboard';
import {AboutPage} from './pages/public/AboutPage';
import {HomePage} from './pages/public/HomePage';
import {PublicMapPage} from './pages/public/PublicMapPage';
import {PublicReportsPage} from './pages/public/PublicReportsPage';
import {TrackApplicationPage} from './pages/public/TrackApplicationPage';
import {AiAssessmentPage} from './pages/shared/AiAssessmentPage';
import {NotificationsPanel} from './pages/shared/NotificationsPanel';
import {PlantationMonitoringPanel} from './pages/shared/PlantationMonitoringPanel';
import {ProfilePanel} from './pages/shared/ProfilePanel';
import {RemovalMonitoringPanel} from './pages/shared/RemovalMonitoringPanel';
import {SatelliteMonitoringPanel} from './pages/shared/SatelliteMonitoringPanel';

function ProtectedRoleRoute({
  allowed,
  role,
}: {
  allowed: RoleCode[];
  role: RoleCode;
}) {
  const {user, loading} = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F5F7F4] text-sm text-[#465B4C]">
        Verifying TREE GUARD session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (!user.roles.some((r) => allowed.includes(r))) {
    return <Navigate to="/unauthorized" replace />;
  }
  return <DashboardLayout role={role} />;
}

export default function App() {
  return (
    <ModeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public Website & Auth */}
            <Route element={<PublicLayout />}>
              <Route path="/" element={<HomePage />} />
              <Route path="/about" element={<AboutPage />} />
              <Route path="/map" element={<PublicMapPage />} />
              <Route path="/track" element={<TrackApplicationPage />} />
              <Route path="/reports" element={<PublicReportsPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/signup" element={<SignUpPage />} />
              <Route path="/setup-admin" element={<SetupAdminPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/unauthorized" element={<UnauthorizedPage />} />
              <Route path="/logout" element={<LogoutPage />} />
            </Route>

            {/* Citizen Portal */}
            <Route element={<ProtectedRoleRoute allowed={['CITIZEN', 'ADMIN']} role="CITIZEN" />}>
              <Route path="/citizen/dashboard" element={<CitizenDashboard />} />
              <Route path="/citizen/apply" element={<NewApplicationWizard />} />
              <Route path="/citizen/applications" element={<CitizenDashboard />} />
              <Route path="/citizen/map" element={<GisTreeMap />} />
              <Route path="/citizen/plantations" element={<PlantationMonitoringPanel />} />
              <Route path="/citizen/removals" element={<RemovalMonitoringPanel />} />
              <Route path="/citizen/notifications" element={<NotificationsPanel />} />
              <Route path="/citizen/profile" element={<ProfilePanel />} />
            </Route>

            {/* VAO Portal */}
            <Route element={<ProtectedRoleRoute allowed={['VAO', 'ADMIN']} role="VAO" />}>
              <Route path="/vao/dashboard" element={<VaoDashboard />} />
              <Route path="/vao/queue" element={<VaoDashboard />} />
              <Route path="/vao/map" element={<GisTreeMap />} />
              <Route path="/vao/notifications" element={<NotificationsPanel />} />
              <Route path="/vao/profile" element={<ProfilePanel />} />
            </Route>

            {/* Tahsildar Portal */}
            <Route element={<ProtectedRoleRoute allowed={['TAHSILDAR', 'ADMIN']} role="TAHSILDAR" />}>
              <Route path="/tahsildar/dashboard" element={<TahsildarDashboard />} />
              <Route path="/tahsildar/queue" element={<TahsildarDashboard />} />
              <Route path="/tahsildar/map" element={<GisTreeMap />} />
              <Route path="/tahsildar/notifications" element={<NotificationsPanel />} />
              <Route path="/tahsildar/profile" element={<ProfilePanel />} />
            </Route>

            {/* Forest Department Field Officer Portal */}
            <Route element={<ProtectedRoleRoute allowed={['FOREST_OFFICER', 'ADMIN']} role="FOREST_OFFICER" />}>
              <Route path="/forest/dashboard" element={<ForestDashboard />} />
              <Route path="/forest/inspections" element={<FieldInspectionPage />} />
              <Route path="/forest/map" element={<GisTreeMap />} />
              <Route path="/forest/ai" element={<AiAssessmentPage />} />
              <Route path="/forest/removals" element={<RemovalMonitoringPanel />} />
              <Route path="/forest/plantations" element={<PlantationMonitoringPanel />} />
              <Route path="/forest/satellite" element={<SatelliteMonitoringPanel />} />
              <Route path="/forest/notifications" element={<NotificationsPanel />} />
              <Route path="/forest/profile" element={<ProfilePanel />} />
            </Route>

            {/* Sub-Collector / Approving Authority Portal */}
            <Route element={<ProtectedRoleRoute allowed={['SUB_COLLECTOR', 'ADMIN']} role="SUB_COLLECTOR" />}>
              <Route path="/authority/dashboard" element={<AuthorityDashboard />} />
              <Route path="/authority/pending" element={<AuthorityDashboard />} />
              <Route path="/authority/inspections" element={<FieldInspectionPage />} />
              <Route path="/authority/ai" element={<AiAssessmentPage />} />
              <Route path="/authority/map" element={<GisTreeMap />} />
              <Route path="/authority/compliance" element={<PlantationMonitoringPanel />} />
              <Route path="/authority/reports" element={<PublicReportsPage />} />
              <Route path="/authority/notifications" element={<NotificationsPanel />} />
              <Route path="/authority/profile" element={<ProfilePanel />} />
            </Route>

            {/* System / District Administrator Portal */}
            <Route element={<ProtectedRoleRoute allowed={['ADMIN']} role="ADMIN" />}>
              <Route path="/admin/dashboard" element={<AdminDashboard />} />
              <Route path="/admin/users" element={<AdminUsersPage />} />
              <Route path="/admin/applications" element={<AdminAllApplicationsPage />} />
              <Route path="/admin/workflows" element={<AdminWorkflowsPage />} />
              <Route path="/admin/gis" element={<AdminGisManagePage />} />
              <Route path="/admin/removals" element={<RemovalMonitoringPanel />} />
              <Route path="/admin/plantations" element={<PlantationMonitoringPanel />} />
              <Route path="/admin/satellite" element={<SatelliteMonitoringPanel />} />
              <Route path="/admin/reports" element={<PublicReportsPage />} />
              <Route path="/admin/integrations" element={<IntegrationHealthPage />} />
              <Route path="/admin/audit" element={<AdminAuditLogsPage />} />
              <Route path="/admin/notifications" element={<NotificationsPanel />} />
              <Route path="/admin/profile" element={<ProfilePanel />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ModeProvider>
  );
}
