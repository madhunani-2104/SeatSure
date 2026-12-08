import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AnimatedBackground } from "./components/AnimatedBackground";
import { AppShell } from "./components/AppShell";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AssistantPage } from "./pages/AssistantPage";
import { AttendeeDashboardPage } from "./pages/AttendeeDashboardPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { EventsPage } from "./pages/EventsPage";
import { GroupJoinPage } from "./pages/GroupJoinPage";
import { GroupsPage } from "./pages/GroupsPage";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { MyBookingsPage } from "./pages/MyBookingsPage";
import { OrganiserDashboardPage } from "./pages/OrganiserDashboardPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RegisterPage } from "./pages/RegisterPage";
import type { UserRole } from "./types/api";

function AuthedPage({
  children,
  requiredRole,
}: {
  children: ReactNode;
  requiredRole?: UserRole;
}) {
  return (
    <ProtectedRoute requiredRole={requiredRole}>
      <AppShell>{children}</AppShell>
    </ProtectedRoute>
  );
}

export function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <AnimatedBackground />
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route
              path="/dashboard"
              element={
                <AuthedPage>
                  <AttendeeDashboardPage />
                </AuthedPage>
              }
            />
            <Route
              path="/events"
              element={
                <AuthedPage>
                  <EventsPage />
                </AuthedPage>
              }
            />
            <Route
              path="/events/:eventId"
              element={
                <AuthedPage>
                  <EventDetailPage />
                </AuthedPage>
              }
            />
            <Route
              path="/bookings"
              element={
                <AuthedPage>
                  <MyBookingsPage />
                </AuthedPage>
              }
            />
            <Route
              path="/groups"
              element={
                <AuthedPage>
                  <GroupsPage />
                </AuthedPage>
              }
            />
            <Route
              path="/groups/:groupId"
              element={
                <AuthedPage>
                  <GroupsPage />
                </AuthedPage>
              }
            />
            <Route
              path="/groups/join/:inviteToken"
              element={
                <AuthedPage>
                  <GroupJoinPage />
                </AuthedPage>
              }
            />
            <Route
              path="/assistant"
              element={
                <AuthedPage>
                  <AssistantPage />
                </AuthedPage>
              }
            />
            <Route
              path="/profile"
              element={
                <AuthedPage>
                  <ProfilePage />
                </AuthedPage>
              }
            />
            <Route
              path="/organiser"
              element={
                <AuthedPage requiredRole="organiser">
                  <OrganiserDashboardPage />
                </AuthedPage>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}

export default App;
