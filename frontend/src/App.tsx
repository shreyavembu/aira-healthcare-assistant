import type { ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { hasClinicalAccess } from './lib/access'
import { useAuth } from './lib/auth'
import type { Role } from './lib/types'
import About from './pages/About'
import Admin from './pages/Admin'
import Analytics from './pages/Analytics'
import Appointments from './pages/Appointments'
import BookAppointment from './pages/BookAppointment'
import Consultation from './pages/Consultation'
import ConsultationDetail from './pages/ConsultationDetail'
import Consultations from './pages/Consultations'
import Dashboard from './pages/Dashboard'
import DoctorApplicationReview from './pages/DoctorApplicationReview'
import DoctorAppointment from './pages/DoctorAppointment'
import DoctorApplications from './pages/DoctorApplications'
import DoctorCalendar from './pages/DoctorCalendar'
import DoctorPatient from './pages/DoctorPatient'
import DoctorPatients from './pages/DoctorPatients'
import DoctorRegister from './pages/DoctorRegister'
import FindDoctor from './pages/FindDoctor'
import History from './pages/History'
import Knowledge from './pages/Knowledge'
import Login from './pages/Login'
import MyApplication from './pages/MyApplication'
import Profile from './pages/Profile'
import Register from './pages/Register'
import Reports from './pages/Reports'
import ReviewQueue from './pages/ReviewQueue'
import VerifyEmail from './pages/VerifyEmail'
import Welcome from './pages/Welcome'

/** Where a signed-out visitor is sent: the sign-in page that matches the area they tried to open. */
function signInFor(path: string) {
  if (path.startsWith('/admin')) return '/admin/login'
  if (path.startsWith('/doctor/') || path.startsWith('/application')) return '/for-doctors/login'
  return path === '/' ? '/welcome' : '/login'
}

/**
 * Front-end route guard. It only decides what to SHOW: every API endpoint enforces the same rules on the server.
 * roles:    which account types may open the page
 * clinical: doctors additionally need approved credentials (patients and admins are unaffected)
 */
function RequireAuth({ children, roles, clinical }: { children: ReactNode; roles?: Role[]; clinical?: boolean }) {
  const { user, loading, signedOut } = useAuth()
  const location = useLocation()
  if (loading) return <Spinner />
  if (!user && signedOut) return <Navigate to="/welcome" replace />
  if (!user) return <Navigate to={signInFor(location.pathname)} state={{ from: location }} replace />
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />
  if (clinical && user.role === 'doctor' && !hasClinicalAccess(user)) return <Navigate to="/application" replace />
  return <>{children}</>
}

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner label="Starting AIRA…" />
  const publicOnly = (el: ReactNode) => (user ? <Navigate to="/" replace /> : el)
  return (
    <Routes>
      <Route path="/welcome" element={publicOnly(<Welcome />)} />
      <Route path="/login" element={publicOnly(<Login portal="patient" />)} />
      <Route path="/register" element={publicOnly(<Register />)} />
      <Route path="/for-doctors" element={<Navigate to="/for-doctors/login" replace />} />
      <Route path="/for-doctors/login" element={publicOnly(<Login portal="doctor" />)} />
      <Route path="/for-doctors/register" element={publicOnly(<DoctorRegister />)} />
      <Route path="/admin/login" element={publicOnly(<Login portal="admin" />)} />
      <Route path="/verify-email" element={publicOnly(<VerifyEmail />)} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        {/* patient */}
        <Route path="consult/:id" element={<RequireAuth roles={['patient']}><Consultation /></RequireAuth>} />
        <Route path="consultations" element={<RequireAuth roles={['patient']}><Consultations /></RequireAuth>} />
        <Route path="history" element={<RequireAuth roles={['patient']}><History /></RequireAuth>} />
        <Route path="reports" element={<RequireAuth roles={['patient']}><Reports /></RequireAuth>} />
        <Route path="profile" element={<RequireAuth roles={['patient']}><Profile /></RequireAuth>} />
        <Route path="appointments" element={<RequireAuth roles={['patient']}><Appointments /></RequireAuth>} />
        <Route path="appointments/book" element={<RequireAuth roles={['patient']}><BookAppointment /></RequireAuth>} />
        {/* shared; doctors need approved credentials */}
        <Route path="consultations/:id" element={<RequireAuth clinical><ConsultationDetail /></RequireAuth>} />
        <Route path="doctors" element={<RequireAuth clinical><FindDoctor /></RequireAuth>} />
        <Route path="analytics" element={<RequireAuth clinical><Analytics /></RequireAuth>} />
        <Route path="knowledge" element={<RequireAuth clinical><Knowledge /></RequireAuth>} />
        <Route path="about" element={<About />} />
        {/* doctor */}
        <Route path="application" element={<RequireAuth roles={['doctor']}><MyApplication /></RequireAuth>} />
        <Route path="doctor/patients" element={<RequireAuth roles={['doctor', 'admin']} clinical><DoctorPatients /></RequireAuth>} />
        <Route path="doctor/patients/:id" element={<RequireAuth roles={['doctor', 'admin']} clinical><DoctorPatient /></RequireAuth>} />
        <Route path="doctor/calendar" element={<RequireAuth roles={['doctor']} clinical><DoctorCalendar /></RequireAuth>} />
        <Route path="doctor/appointments/:id" element={<RequireAuth roles={['doctor']} clinical><DoctorAppointment /></RequireAuth>} />
        <Route path="doctor/review" element={<RequireAuth roles={['doctor', 'admin']} clinical><ReviewQueue /></RequireAuth>} />
        {/* admin */}
        <Route path="admin" element={<RequireAuth roles={['admin']}><Admin /></RequireAuth>} />
        <Route path="admin/doctor-applications" element={<RequireAuth roles={['admin']}><DoctorApplications /></RequireAuth>} />
        <Route path="admin/doctor-applications/:id" element={<RequireAuth roles={['admin']}><DoctorApplicationReview /></RequireAuth>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
