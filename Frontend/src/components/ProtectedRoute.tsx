import { Loader2 } from "lucide-react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/lib/useAuth";

/**
 * Wrapper de rutas protegidas:
 * - Mientras `isLoading`, muestra un spinner (estamos restaurando sesión).
 * - Si no hay user, redirige a /login pasando `state.from` para volver después.
 * - Si hay user, renderiza los children.
 */
export default function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen grid place-items-center bg-bg-deep">
        <Loader2 size={28} className="animate-spin text-fg-3" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}
