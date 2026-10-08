/** Piezas compartidas por la pantalla "Facturación" (preliminares de factura).
 *
 * Mismo lenguaje visual que "Mi empresa" y "Facturas": tarjetas de 18 px,
 * etiquetas en mayúsculas pequeñas, inputs con fondo `bg-deep` y foco
 * petróleo, avisos con icono. Todo accesible: cada control tiene su `label`,
 * los errores se anuncian con `aria-describedby` y los grupos de opciones son
 * `radiogroup` navegables con las flechas del teclado.
 */
import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { AlertCircle, AlertTriangle, Info } from "lucide-react";

export const INPUT_CLS =
  "w-full min-w-0 px-3 py-2 text-[14px] bg-bg-deep border border-line-2 rounded-md " +
  "text-fg-1 placeholder:text-fg-4 outline-none transition-shadow " +
  "focus:border-brand focus:shadow-ring-focus disabled:opacity-50 dark:[color-scheme:dark]";

export const INPUT_ERROR_CLS = "!border-not-worked focus:!shadow-[0_0_0_3px_rgba(201,74,74,0.2)]";

export const LABEL_CLS = "text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em]";

/** id del texto de ayuda/error de un campo (para `aria-describedby`). */
export function ayudaId(id: string): string {
  return `${id}-ayuda`;
}

/** Clases de un input según tenga error o no. */
export function inputCls(error?: string | null, extra = ""): string {
  return `${INPUT_CLS} ${error ? INPUT_ERROR_CLS : ""} ${extra}`;
}

/** Etiqueta + control + ayuda o error. El control debe usar `id` y
 *  `aria-describedby={ayudaId(id)}`. */
export function Campo({
  id,
  label,
  hint,
  error,
  aviso,
  children,
  className = "",
  opcional,
}: {
  id: string;
  label: string;
  hint?: ReactNode;
  error?: string | null;
  aviso?: string | null;
  children: ReactNode;
  className?: string;
  opcional?: boolean;
}) {
  return (
    <div className={`flex flex-col gap-1.5 min-w-0 ${className}`}>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className={LABEL_CLS}>
          {label}
        </label>
        {opcional && <span className="text-[11px] text-fg-3">opcional</span>}
      </div>
      {children}
      <div id={ayudaId(id)} aria-live="polite">
        {error ? (
          <p className="m-0 flex items-start gap-1.5 text-[12.5px] text-not-worked-strong leading-snug">
            <AlertCircle size={13} className="shrink-0 mt-[2px]" aria-hidden />
            {error}
          </p>
        ) : aviso ? (
          <p className="m-0 flex items-start gap-1.5 text-[12.5px] text-fg-2 leading-snug">
            <AlertTriangle size={13} className="shrink-0 mt-[2px] text-warn" aria-hidden />
            {aviso}
          </p>
        ) : hint ? (
          <p className="m-0 text-[12.5px] text-fg-3 leading-snug">{hint}</p>
        ) : null}
      </div>
    </div>
  );
}

/** Tarjeta de sección con título (h2) y descripción opcional. */
export function Seccion({
  titulo,
  descripcion,
  paso,
  children,
  accion,
  id,
}: {
  titulo: string;
  descripcion?: ReactNode;
  paso?: number;
  children: ReactNode;
  accion?: ReactNode;
  id?: string;
}) {
  return (
    <section
      id={id}
      aria-labelledby={id ? `${id}-titulo` : undefined}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-4 sm:p-5 min-w-0"
    >
      <div className="flex items-start justify-between gap-3 mb-4">
        <div className="flex items-start gap-3 min-w-0">
          {paso !== undefined && (
            <span
              className="w-7 h-7 rounded-full bg-info-bg text-brand border border-[rgba(20,82,94,0.18)] grid place-items-center text-[13px] font-bold shrink-0 dark:text-brand-100"
              aria-hidden
            >
              {paso}
            </span>
          )}
          <div className="min-w-0">
            <h2
              id={id ? `${id}-titulo` : undefined}
              className="m-0 text-[16px] font-bold text-ink tracking-tight leading-tight"
            >
              {titulo}
            </h2>
            {descripcion && (
              <p className="m-0 mt-1 text-[13px] text-fg-3 leading-snug">{descripcion}</p>
            )}
          </div>
        </div>
        {accion && <div className="shrink-0">{accion}</div>}
      </div>
      {children}
    </section>
  );
}

export interface OpcionSegmentada<T extends string> {
  valor: T;
  etiqueta: string;
  icono?: ReactNode;
}

/** Grupo de opciones excluyentes (radiogroup). Flechas para moverse. */
export function Segmentado<T extends string>({
  opciones,
  valor,
  onChange,
  etiqueta,
  etiquetaId,
  className = "",
  compacto = false,
}: {
  opciones: OpcionSegmentada<T>[];
  valor: T;
  onChange: (v: T) => void;
  /** Nombre accesible del grupo (si no hay un label visible con `etiquetaId`). */
  etiqueta?: string;
  etiquetaId?: string;
  className?: string;
  compacto?: boolean;
}) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  const indice = Math.max(
    0,
    opciones.findIndex((o) => o.valor === valor),
  );
  const mover = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    let siguiente = -1;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") siguiente = (i + 1) % opciones.length;
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") siguiente = (i - 1 + opciones.length) % opciones.length;
    else if (e.key === "Home") siguiente = 0;
    else if (e.key === "End") siguiente = opciones.length - 1;
    if (siguiente < 0) return;
    e.preventDefault();
    onChange(opciones[siguiente].valor);
    refs.current[siguiente]?.focus();
  };
  return (
    <div
      role="radiogroup"
      aria-label={etiquetaId ? undefined : etiqueta}
      aria-labelledby={etiquetaId}
      className={`flex items-stretch gap-1 bg-bg-deep border border-line-2 rounded-md p-1 min-w-0 ${className}`}
    >
      {opciones.map((o, i) => {
        const activo = i === indice;
        return (
          <button
            key={o.valor}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={activo}
            tabIndex={activo ? 0 : -1}
            onClick={() => onChange(o.valor)}
            onKeyDown={(e) => mover(e, i)}
            className={`pressable flex-1 min-w-0 inline-flex items-center justify-center gap-1.5 rounded-[8px] font-semibold transition-colors outline-none focus-visible:shadow-ring-focus ${
              compacto ? "px-2 py-1.5 text-[12.5px]" : "px-2.5 py-2 text-[13px]"
            } ${
              activo
                ? "bg-brand text-white shadow-1"
                : "text-fg-2 hover:text-fg-1 hover:bg-surface"
            }`}
          >
            {o.icono}
            <span className="text-center leading-tight">{o.etiqueta}</span>
          </button>
        );
      })}
    </div>
  );
}

type TipoAviso = "info" | "aviso" | "error";

const ESTILO_AVISO: Record<TipoAviso, { caja: string; icono: ReactNode }> = {
  info: {
    caja: "bg-info-bg border-[rgba(20,82,94,0.18)] text-fg-1",
    icono: <Info size={16} className="text-brand dark:text-brand-200 shrink-0 mt-0.5" aria-hidden />,
  },
  aviso: {
    caja: "bg-warn-bg border-[rgba(204,138,31,0.4)] text-fg-1",
    icono: <AlertTriangle size={16} className="text-warn shrink-0 mt-0.5" aria-hidden />,
  },
  error: {
    caja: "bg-not-worked-bg border-[rgba(201,74,74,0.35)] text-not-worked-strong",
    icono: <AlertCircle size={16} className="shrink-0 mt-0.5" aria-hidden />,
  },
};

/** Banda de aviso con icono. `accion` va debajo del texto en celular.
 *  `silencioso`: repite algo que ya se anuncia en otro lugar (sin rol vivo). */
export function Aviso({
  tipo = "info",
  children,
  accion,
  className = "",
  silencioso = false,
}: {
  tipo?: TipoAviso;
  children: ReactNode;
  accion?: ReactNode;
  className?: string;
  silencioso?: boolean;
}) {
  const estilo = ESTILO_AVISO[tipo];
  return (
    <div
      role={silencioso ? undefined : tipo === "error" ? "alert" : "status"}
      className={`flex items-start gap-2.5 px-3.5 py-3 rounded-md border text-[13px] leading-snug ${estilo.caja} ${className}`}
    >
      {estilo.icono}
      <div className="flex-1 min-w-0 flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
        <div className="flex-1 min-w-0">{children}</div>
        {accion && <div className="shrink-0">{accion}</div>}
      </div>
    </div>
  );
}

/** Fila "etiqueta ........ S/ 1,234.00" del resumen. */
export function FilaMonto({
  etiqueta,
  valor,
  fuerte = false,
  sutil = false,
}: {
  etiqueta: ReactNode;
  valor: ReactNode;
  fuerte?: boolean;
  sutil?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 min-w-0">
      <dt className={`text-[13px] ${fuerte ? "font-semibold text-fg-1" : sutil ? "text-fg-3" : "text-fg-2"}`}>
        {etiqueta}
      </dt>
      <dd
        className={`m-0 font-mono tabular text-right whitespace-nowrap ${
          fuerte ? "text-[15px] font-bold text-ink" : sutil ? "text-[13px] text-fg-3" : "text-[13.5px] font-semibold text-fg-1"
        }`}
      >
        {valor}
      </dd>
    </div>
  );
}

/** Enlace con aspecto de botón secundario (para PDFs y navegación). */
export const ENLACE_BOTON_CLS =
  "pressable inline-flex items-center justify-center gap-2 px-3.5 h-10 rounded-md border border-line-2 bg-surface text-fg-1 text-sm font-semibold hover:bg-surface-2 transition-colors outline-none focus-visible:shadow-ring-focus";
