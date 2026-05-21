import { useEffect, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AlertCircle, Eye, EyeOff, Loader2, LogIn, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/useAuth";

interface LocationState {
  from?: { pathname?: string };
}

export default function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as LocationState | null)?.from?.pathname || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [showPw, setShowPw] = useState(false);

  // Si ya está logueado, redirigir directo
  useEffect(() => {
    if (!auth.isLoading && auth.user) {
      navigate(fromPath, { replace: true });
    }
  }, [auth.isLoading, auth.user, fromPath, navigate]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await auth.login({ email: email.trim(), password, remember_me: remember });
    if (ok) {
      navigate(fromPath, { replace: true });
    }
  };

  // Mostrar spinner mientras hace la validación inicial de sesión
  if (auth.isLoading) {
    return (
      <div className="min-h-screen grid place-items-center bg-bg-deep">
        <Loader2 size={28} className="animate-spin text-fg-3" />
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-bg-deep px-4">
      <div className="w-full max-w-[420px]">
        {/* Logo / branding */}
        <div className="text-center mb-6">
          <div className="inline-flex items-center gap-2.5 mb-2">
            <div className="w-10 h-10 rounded-md bg-brand grid place-items-center text-white font-bold text-lg">
              b
            </div>
            <span className="text-2xl font-extrabold tracking-tight text-ink">
              bov<span className="text-brand">App</span>
            </span>
          </div>
          <p className="text-sm text-fg-3">Iniciá sesión para entrar a tu cuenta</p>
        </div>

        <form
          onSubmit={submit}
          className="bg-surface border border-line rounded-[16px] shadow-2 p-7 flex flex-col gap-4"
          autoComplete="on"
        >
          {auth.lastError && (
            <div className="flex items-start gap-2 px-3 py-2 rounded-md bg-not-worked-bg border border-not-worked/30 text-not-worked-strong text-sm">
              <AlertCircle size={16} className="mt-0.5 flex-none" />
              <div className="flex-1">{auth.lastError}</div>
              <button
                type="button"
                onClick={auth.clearError}
                className="text-xs font-semibold hover:underline"
              >
                cerrar
              </button>
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <label htmlFor="email" className="text-[12px] font-semibold text-fg-2">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="tu@email.com"
              className="px-3 py-2.5 text-sm bg-bg border border-line-2 rounded-md text-fg-1 placeholder:text-fg-3 outline-none focus:border-brand transition-colors"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-[12px] font-semibold text-fg-2">
              Contraseña
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPw ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3 py-2.5 pr-10 text-sm bg-bg border border-line-2 rounded-md text-fg-1 placeholder:text-fg-3 outline-none focus:border-brand transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? "Ocultar contraseña" : "Mostrar contraseña"}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 rounded text-fg-3 hover:text-fg-1 hover:bg-bg-deep"
              >
                {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-sm text-fg-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
              className="w-4 h-4 accent-brand"
            />
            Mantener sesión iniciada (30 días)
          </label>

          <button
            type="submit"
            disabled={auth.isAuthenticating || !email || !password}
            className="inline-flex items-center justify-center gap-2 h-11 mt-2 rounded-md bg-brand text-white font-semibold text-sm hover:bg-brand-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {auth.isAuthenticating ? (
              <>
                <Loader2 size={16} className="animate-spin" />
                Ingresando…
              </>
            ) : (
              <>
                <LogIn size={16} />
                Iniciar sesión
              </>
            )}
          </button>

          <div className="flex items-center justify-center gap-1.5 text-[11px] text-fg-3 pt-1">
            <Sparkles size={12} className="text-brand" />
            <span>Sia · BovApp</span>
          </div>
        </form>

        <p className="text-center text-[11px] text-fg-3 mt-4">
          Solo cuentas creadas por el administrador. Si no tenés acceso, pedíselo
          al super-admin de la empresa.
        </p>
      </div>
    </div>
  );
}
