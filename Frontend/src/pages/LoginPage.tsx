/** LoginPage (Fase 13.13 — rediseño).
 *
 * Pantalla de login. Cambios:
 *  - Background con ambient-mesh + bg-bg (vs bg-bg-deep flat)
 *  - Logo hero con orb brand + shadow-glow-brand + halo pulse sutil
 *  - Tipografía "bovApp" con tracking-tightest
 *  - Form card rounded-[18px] + border + shadow-2 + motion entrance staggered
 *  - Eyebrows consistentes en labels
 *  - Inputs con bg-bg-deep + focus-visible:ring-brand/25
 *  - Botón submit con bg-brand + shadow-glow-brand cuando habilitado
 *  - Error banner con AlertCircle + AnimatePresence
 *  - Footer "Sia · BovApp" con icon brand-pulse sutil
 *  - Eye/EyeOff con .pressable + transición
 */
import { useEffect, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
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

  useEffect(() => {
    if (!auth.isLoading && auth.user) {
      navigate(fromPath, { replace: true });
    }
  }, [auth.isLoading, auth.user, fromPath, navigate]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await auth.login({
      email: email.trim(),
      password,
      remember_me: remember,
    });
    if (ok) {
      navigate(fromPath, { replace: true });
    }
  };

  // Spinner mientras valida sesión inicial
  if (auth.isLoading) {
    return (
      <div className="min-h-screen grid place-items-center bg-bg ambient-mesh">
        <Loader2 size={28} className="animate-spin text-fg-3" />
      </div>
    );
  }

  const canSubmit = email.length > 0 && password.length > 0 && !auth.isAuthenticating;

  return (
    <div className="min-h-[100dvh] flex items-center justify-center bg-bg ambient-mesh px-4 py-8 relative overflow-hidden">
      {/* Glow ambient en la mitad de pantalla — refuerza la presencia brand */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            "radial-gradient(ellipse 60% 50% at 50% 35%, rgb(20 82 94 / 0.08), transparent 70%)",
        }}
        aria-hidden
      />

      <div className="w-full max-w-[420px] relative">
        {/* Logo hero */}
        <motion.div
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.36, ease: [0.2, 0.8, 0.2, 1] }}
          className="text-center mb-7"
        >
          <div className="inline-flex items-center gap-2.5 mb-3">
            <div className="relative">
              <span
                className="absolute inset-0 rounded-md animate-brand-pulse"
                style={{
                  background:
                    "radial-gradient(circle, rgb(20 82 94 / 0.25) 0%, transparent 70%)",
                }}
                aria-hidden
              />
              <div className="relative w-11 h-11 rounded-md bg-brand grid place-items-center text-white font-extrabold text-[18px] shadow-glow-brand">
                b
              </div>
            </div>
            <span className="text-[28px] font-extrabold tracking-tightest text-ink leading-none">
              bov<span className="text-brand">App</span>
            </span>
          </div>
          <p className="text-[13.5px] text-fg-3 leading-snug">
            Inicia sesión para entrar a tu cuenta
          </p>
        </motion.div>

        {/* Form card */}
        <motion.form
          initial={{ opacity: 0, y: 8, scale: 0.985 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.4, delay: 0.08, ease: [0.2, 0.8, 0.2, 1] }}
          onSubmit={submit}
          className="bg-surface/90 backdrop-blur-md border border-line rounded-[18px] shadow-2 p-7 flex flex-col gap-4"
          autoComplete="on"
        >
          {/* Error banner con AlertCircle + AnimatePresence */}
          <AnimatePresence>
            {auth.lastError && (
              <motion.div
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
                className="flex items-start gap-2.5 px-3 py-2.5 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-not-worked-strong text-[13px]"
              >
                <AlertCircle size={15} className="mt-0.5 flex-none" />
                <div className="flex-1 leading-snug">{auth.lastError}</div>
                <button
                  type="button"
                  onClick={auth.clearError}
                  className="pressable text-[12px] font-semibold hover:underline shrink-0"
                >
                  cerrar
                </button>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Email */}
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="email"
              className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]"
            >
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
              className="px-3 py-2.5 text-[13.5px] bg-bg-deep border border-line-2 rounded-md text-fg-1 placeholder:text-fg-3 outline-none transition-shadow focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
            />
          </div>

          {/* Password con toggle show/hide */}
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="password"
              className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]"
            >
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
                className="w-full px-3 py-2.5 pr-11 text-[13.5px] bg-bg-deep border border-line-2 rounded-md text-fg-1 placeholder:text-fg-3 outline-none transition-shadow focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? "Ocultar contraseña" : "Mostrar contraseña"}
                className="pressable absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-bg-deep transition-colors"
              >
                {showPw ? (
                  <EyeOff size={14} strokeWidth={2.2} />
                ) : (
                  <Eye size={14} strokeWidth={2.2} />
                )}
              </button>
            </div>
          </div>

          {/* Remember me */}
          <label className="inline-flex items-center gap-2 text-[13px] text-fg-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
              className="w-4 h-4 accent-brand cursor-pointer"
            />
            Mantener sesión iniciada{" "}
            <span className="text-fg-3 text-[11px]">(30 días)</span>
          </label>

          {/* Submit con shadow-glow-brand */}
          <button
            type="submit"
            disabled={!canSubmit}
            className={`pressable inline-flex items-center justify-center gap-2 h-11 mt-2 rounded-md font-semibold text-[14px] transition-all ${
              canSubmit
                ? "bg-brand text-white hover:bg-brand-500 shadow-glow-brand"
                : "bg-bg-deep text-fg-3 border border-line-2 cursor-not-allowed"
            }`}
          >
            {auth.isAuthenticating ? (
              <>
                <Loader2 size={15} className="animate-spin" />
                Ingresando…
              </>
            ) : (
              <>
                <LogIn size={15} strokeWidth={2.4} />
                Iniciar sesión
              </>
            )}
          </button>

          {/* Footer del card con orb brand sutil */}
          <div className="flex items-center justify-center gap-1.5 text-[11px] text-fg-3 pt-1">
            <Sparkles size={11} className="text-brand" strokeWidth={2.4} />
            <span className="font-medium">Sia · BovApp</span>
          </div>
        </motion.form>

        {/* Caption externa */}
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.4, delay: 0.32 }}
          className="text-center text-[11px] text-fg-3 mt-4 leading-snug max-w-[340px] mx-auto"
        >
          Solo cuentas creadas por el administrador. Si no tienes acceso, pídeselo
          al super-admin de la empresa.
        </motion.p>
      </div>
    </div>
  );
}
