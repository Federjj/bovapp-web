import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "@/components/AppLayout";
import ProtectedRoute from "@/components/ProtectedRoute";
import BusesPage from "@/pages/BusesPage";
import BusinessProfilePage from "@/pages/BusinessProfilePage";
import CalendarPage from "@/pages/CalendarPage";
import ChatPage from "@/pages/ChatPage";
import DashboardPage from "@/pages/DashboardPage";
import DocumentsPage from "@/pages/DocumentsPage";
import FacturacionPage from "@/pages/FacturacionPage";
import GastosPage from "@/pages/GastosPage";
import InvoicesPage from "@/pages/InvoicesPage";
import LoginPage from "@/pages/LoginPage";
import NotificationsPage from "@/pages/NotificationsPage";
import NuevaPreliminarPage from "@/pages/NuevaPreliminarPage";
import { AuthProvider } from "@/lib/useAuth";
import { ThemeProvider } from "@/lib/useTheme";

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Routes>
          {/* Pública */}
          <Route path="/login" element={<LoginPage />} />

          {/* Protegidas: requieren sesión válida */}
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<Navigate to="/calendar" replace />} />
            <Route path="/calendar" element={<CalendarPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/gastos" element={<GastosPage />} />
            <Route path="/invoices" element={<InvoicesPage />} />
            <Route path="/facturacion" element={<FacturacionPage />} />
            <Route path="/facturacion/nueva" element={<NuevaPreliminarPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/buses" element={<BusesPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/business" element={<BusinessProfilePage />} />
            <Route path="*" element={<Navigate to="/calendar" replace />} />
          </Route>
        </Routes>
      </AuthProvider>
    </ThemeProvider>
  );
}
