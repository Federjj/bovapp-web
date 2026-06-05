/** SiaOrb — icono "personaje" de Sia (Fase 16).
 *
 * Reemplaza el `<Sparkles>` de lucide en los lugares donde Sia se presenta
 * como AVATAR/IDENTIDAD (no como icono genérico de feature IA). Esfera
 * cristalina con "agua/hielo" girando alrededor de un centro tipo dona.
 *
 * Layered en 4 capas div + CSS (NO SVG — el conic-gradient animado da
 * el efecto de remolino mejor que cualquier path SVG):
 *
 *   1. Base       → radial-gradient teal claro→oscuro (la "esfera")
 *   2. Anillo agua→ conic-gradient blanco translúcido + mask radial para
 *                   recortar el centro y dejar solo el ring. Anima rotando.
 *   3. Donut hole → círculo interior más oscuro con inner shadow
 *                   (sensación de "agujero" / lente)
 *   4. Highlight  → reflejo blanco arriba-izquierda (la luz cristalina)
 *
 * Todo respeta el accent brand teal del design system. Escala de 14px
 * (avatar inline) a 56px (FAB) sin perder el efecto.
 *
 * Respeta prefers-reduced-motion: si está activo, NO gira el anillo (sigue
 * la animación pausada en su frame inicial).
 */
import { useReducedMotionPref } from "@/lib/useMediaQuery";

interface SiaOrbProps {
  /** Tamaño en px (lado del cuadrado). Default 24. */
  size?: number;
  /** Clases extra para el wrapper (typical: positioning). */
  className?: string;
  /** Si true, la animación de rotación se desactiva permanente. */
  paused?: boolean;
}

export default function SiaOrb({
  size = 24,
  className = "",
  paused = false,
}: SiaOrbProps) {
  const reduceMotion = useReducedMotionPref();
  const shouldSpin = !paused && !reduceMotion;

  return (
    <span
      className={`relative inline-block flex-none ${className}`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {/* 1. Base: esfera con radial gradient teal */}
      <span
        className="absolute inset-0 rounded-full"
        style={{
          background:
            "radial-gradient(circle at 32% 26%, var(--teal-200, #99e1d9) 0%, var(--teal-400, #14525e) 75%, var(--teal-500, #0d3a44) 100%)",
          boxShadow:
            "inset 0 0 6px rgba(255,255,255,0.18), 0 0 0 0.5px rgba(20,82,94,0.25)",
        }}
      />

      {/* 2. Anillo de "agua/hielo" girando — conic gradient con mask radial
            que recorta el centro dejando solo el ring. mixBlendMode "screen"
            hace que las olas se VEAN sobre la esfera teal sin opacarla. */}
      <span
        className={`absolute inset-0 rounded-full ${shouldSpin ? "sia-orb-spin" : ""}`}
        style={{
          background:
            "conic-gradient(from 0deg, transparent 0deg, rgba(255,255,255,0.55) 70deg, transparent 140deg, rgba(255,255,255,0.35) 230deg, transparent 320deg, rgba(255,255,255,0.45) 360deg)",
          maskImage:
            "radial-gradient(circle, transparent 30%, black 40%, black 92%, transparent 100%)",
          WebkitMaskImage:
            "radial-gradient(circle, transparent 30%, black 40%, black 92%, transparent 100%)",
          mixBlendMode: "screen",
        }}
      />

      {/* 3. Donut hole — el centro oscuro que da sensación de "lente" */}
      <span
        className="absolute rounded-full"
        style={{
          top: "32%",
          left: "32%",
          width: "36%",
          height: "36%",
          background:
            "radial-gradient(circle at 40% 35%, rgba(13, 58, 68, 0.55) 0%, rgba(13, 58, 68, 0.85) 100%)",
          boxShadow:
            "inset 0 1px 2px rgba(0,0,0,0.5), inset 0 -1px 1px rgba(255,255,255,0.15), 0 0 2px rgba(255,255,255,0.3)",
        }}
      />

      {/* 4. Highlight cristalino arriba-izquierda — la "gota" de luz que
            le da el efecto de bola de vidrio. blur sutil para suavizarlo. */}
      <span
        className="absolute rounded-full pointer-events-none"
        style={{
          top: "10%",
          left: "14%",
          width: "32%",
          height: "22%",
          background:
            "radial-gradient(ellipse at 40% 40%, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0.3) 50%, transparent 75%)",
          filter: "blur(0.5px)",
        }}
      />
    </span>
  );
}
