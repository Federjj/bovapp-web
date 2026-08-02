import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
  Receipt,
  Bus as BusIcon,
  Fuel,
  Coins,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  CalendarDay,
  CalendarMonth,
  CalendarOverflowDay,
} from "@/lib/types";
import { busColorAlpha, busColorOr } from "@/lib/busColors";
import { formatSoles, padStart } from "@/lib/format";
import TopBar from "@/components/TopBar";
import { Button, Card } from "@/components/ui";
import { useIsMobile } from "@/lib/useMediaQuery";
import DayDetail from "@/components/calendar/DayDetail";
import DownloadReportModal from "@/components/calendar/DownloadReportModal";
import MonthlyRateBanner from "@/components/calendar/MonthlyRateBanner";
import { DailyNotesList, MonthNotesPanel } from "@/components/calendar/Notes";
import TarifaModal from "@/components/calendar/TarifaModal";

const DAY_LABELS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
const MONTH_NAMES_ES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Setiembre", "Octubre", "Noviembre", "Diciembre",
];
const TODAY = new Date();

/** Grupo de navegación: contenedor glass con borde sutil para juntar
 *  prev/valor/next en una unidad visual coherente. */
function NavGroup({ children }: { children: React.ReactNode }) {
  return (
    <div className="inline-flex items-center gap-0.5 px-1 h-9 rounded-md border border-line bg-bg-deep">
      {children}
    </div>
  );
}

/** Botón de paso (← →) dentro de un NavGroup. */
function NavStep({
  direction,
  onClick,
  label,
}: {
  direction: "prev" | "next";
  onClick: () => void;
  label: string;
}) {
  const Icon = direction === "prev" ? ChevronLeft : ChevronRight;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="w-7 h-7 grid place-items-center rounded text-fg-3 hover:text-fg-1 hover:bg-surface-2 transition-colors pressable"
    >
      <Icon size={15} strokeWidth={2.5} />
    </button>
  );
}

export default function CalendarPage() {
  const [year, setYear] = useState(TODAY.getFullYear());
  const [month, setMonth] = useState(TODAY.getMonth() + 1);
  const [busId, setBusId] = useState<number | null>(null);
  const [selectedDay, setSelectedDay] = useState<number | null>(null);
  // Fecha (ISO) cuyo detalle está abierto. Es lo que maneja el DayDetail.
  // Puede ser un día del mes actual O uno de relleno (otro mes) — en ese
  // caso el DayDetail trae ese mes SIN mover el calendario. `selectedDay`
  // sigue siendo solo el resaltado de la celda del mes visible.
  const [detailFecha, setDetailFecha] = useState<string | null>(null);
  const [tarifaModalOpen, setTarifaModalOpen] = useState(false);
  const [downloadModalOpen, setDownloadModalOpen] = useState(false);

  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const activeBusId =
    busId ?? (busesQuery.data && busesQuery.data.length > 0 ? busesQuery.data[0].id : null);
  const activeBus = busesQuery.data?.find((b) => b.id === activeBusId) ?? null;
  const activeBusColor = busColorOr(activeBus?.color);

  const calendarQuery = useQuery({
    queryKey: ["calendar", activeBusId, year, month],
    queryFn: () => api.getCalendar(activeBusId!, year, month),
    enabled: activeBusId !== null,
    // Mantener el mes anterior visible mientras carga el nuevo →
    // evita el flash de "Cargando calendario…" en cada navegación.
    // El status pasa de "success" a "success" (con `isFetching=true`)
    // en vez de a "loading". Solo arranca con "loading" la primera vez.
    placeholderData: keepPreviousData,
  });

  const goPrevMonth = () => {
    setSelectedDay(null);
    setDetailFecha(null);
    if (month === 1) {
      setYear((y) => y - 1);
      setMonth(12);
    } else {
      setMonth((m) => m - 1);
    }
  };
  const goNextMonth = () => {
    setSelectedDay(null);
    setDetailFecha(null);
    if (month === 12) {
      setYear((y) => y + 1);
      setMonth(1);
    } else {
      setMonth((m) => m + 1);
    }
  };
  const goPrevYear = () => {
    setSelectedDay(null);
    setDetailFecha(null);
    setYear((y) => y - 1);
  };
  const goNextYear = () => {
    setSelectedDay(null);
    setDetailFecha(null);
    setYear((y) => y + 1);
  };
  const goToday = () => {
    setSelectedDay(null);
    setDetailFecha(null);
    setYear(TODAY.getFullYear());
    setMonth(TODAY.getMonth() + 1);
  };

  // Abre el detalle de un día del MES ACTUAL (o lo cierra si se re-clickea).
  // Setea el resaltado (selectedDay) y la fecha del detalle.
  const selectMonthDay = (dayNum: number | null) => {
    if (dayNum === null) {
      setSelectedDay(null);
      setDetailFecha(null);
    } else {
      setSelectedDay(dayNum);
      setDetailFecha(
        `${year}-${String(month).padStart(2, "0")}-${String(dayNum).padStart(2, "0")}`,
      );
    }
  };

  // Abre el detalle de un día de OTRO mes (celda de relleno) SIN mover el
  // calendario. No resalta ninguna celda del mes visible (selectedDay=null).
  const openOverflow = (iso: string) => {
    setSelectedDay(null);
    setDetailFecha(iso);
  };

  const closeDetail = () => {
    setSelectedDay(null);
    setDetailFecha(null);
  };

  const isCurrentMonth =
    year === TODAY.getFullYear() && month === TODAY.getMonth() + 1;
  const isMobile = useIsMobile();

  return (
    <>
      <TopBar
        eyebrow="Sección"
        title="Calendario"
        action={
          <>
            {/* Mini-container glass para nav: agrupa visualmente prev/valor/next.
                Antes eran 6 botones sueltos con un divider invisible. Ahora
                son 2 grupos claramente diferenciados (año / mes). */}
            <NavGroup>
              <NavStep direction="prev" onClick={goPrevYear} label="Año anterior" />
              <span className="font-mono font-bold text-sm min-w-[52px] text-center text-fg-1 tabular">
                {year}
              </span>
              <NavStep direction="next" onClick={goNextYear} label="Año siguiente" />
            </NavGroup>

            <NavGroup>
              <NavStep direction="prev" onClick={goPrevMonth} label="Mes anterior" />
              <span className="font-semibold text-sm min-w-[88px] text-center text-fg-1">
                {MONTH_NAMES_ES[month - 1]}
              </span>
              <NavStep direction="next" onClick={goNextMonth} label="Mes siguiente" />
            </NavGroup>

            {/* Botón Hoy — siempre reserva su slot fijo así no hay layout shift
                cuando aparece/desaparece. Cuando estamos en el mes actual,
                el slot existe pero el botón es invisible + no clickable. */}
            <div className="w-[78px] flex-none">
              <AnimatePresence mode="wait">
                {!isCurrentMonth && (
                  <motion.div
                    key="today-btn"
                    initial={{ opacity: 0, scale: 0.92 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.92 }}
                    transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                  >
                    <Button
                      variant="secondary"
                      icon={<CalendarDays size={14} />}
                      onClick={goToday}
                      className="!h-9 !px-3 !text-xs w-full"
                    >
                      Hoy
                    </Button>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Tarifa + Descargar: en mobile se mueven a una ActionBar más
                abajo (para no saturar el TopBar). En md+ se quedan acá al
                lado de la navegación. */}
            <div className="hidden md:flex items-center gap-2">
              <div className="w-px h-7 bg-line-2 mx-1" />

              <Button
                variant="secondary"
                icon={<Receipt size={16} />}
                onClick={() => setTarifaModalOpen(true)}
                disabled={activeBusId === null}
              >
                Tarifa
              </Button>
              <Button
                variant="primary"
                icon={<FileSpreadsheet size={16} />}
                onClick={() => setDownloadModalOpen(true)}
              >
                Descargar informe
              </Button>
            </div>
          </>
        }
      />

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 p-4 sm:p-5 lg:p-7 overflow-auto flex flex-col gap-4 sm:gap-5">
          {/* Anchor visual: mes + año GRANDES para ubicarse rápido en el scroll.
              AnimatePresence + key={month-year} hace que cambiar de mes
              transicione suave (no snap brusco). En mobile texto más chico. */}
          <div className="flex items-baseline flex-wrap gap-x-3 gap-y-1 pb-3 border-b border-line/60">
            <AnimatePresence mode="wait" initial={false}>
              <motion.h2
                key={`${year}-${month}`}
                initial={{ opacity: 0, x: 12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -12 }}
                transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
                className="text-[24px] sm:text-[34px] font-bold text-ink leading-none tracking-tightest"
              >
                {MONTH_NAMES_ES[month - 1]}
              </motion.h2>
            </AnimatePresence>
            <AnimatePresence mode="wait" initial={false}>
              <motion.span
                key={year}
                initial={{ opacity: 0, x: 8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -8 }}
                transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
                className="text-[24px] sm:text-[34px] font-mono font-extrabold text-brand leading-none tabular"
              >
                {year}
              </motion.span>
            </AnimatePresence>
            {isCurrentMonth && (
              <motion.span
                initial={{ opacity: 0, scale: 0.8 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: 0.05, duration: 0.18 }}
                className="ml-1 text-[10px] font-bold text-brand uppercase tracking-[0.08em] bg-brand-50 border border-brand/20 px-2 py-0.5 rounded-pill animate-brand-pulse"
              >
                Hoy
              </motion.span>
            )}
          </div>

          {/* ActionBar mobile: Tarifa + Descargar — solo se muestra en mobile.
              En md+ están en el TopBar. Aquí ocupan full-width compartido. */}
          {isMobile && (
            <div className="flex gap-2 md:hidden">
              <Button
                variant="secondary"
                icon={<Receipt size={16} />}
                onClick={() => setTarifaModalOpen(true)}
                disabled={activeBusId === null}
                className="flex-1 justify-center"
              >
                Tarifa
              </Button>
              <Button
                variant="primary"
                icon={<FileSpreadsheet size={16} />}
                onClick={() => setDownloadModalOpen(true)}
                className="flex-1 justify-center"
              >
                Descargar
              </Button>
            </div>
          )}

          <BusTabs
            buses={busesQuery.data ?? []}
            activeBusId={activeBusId}
            onChange={(id) => {
              setBusId(id);
              setSelectedDay(null);
            }}
            totals={calendarQuery.data?.totals}
          />

          {busesQuery.isLoading && <Card>Cargando buses…</Card>}
          {busesQuery.isError && <Card>Error cargando buses.</Card>}
          {busesQuery.data?.length === 0 && (
            <Card>No hay buses. Crea uno desde el endpoint POST /api/buses.</Card>
          )}

          {/* Loading: SOLO se muestra en la PRIMERA carga (cuando todavía no
              hay data). Con placeholderData=keepPreviousData, cambiar de mes
              mantiene la data anterior y nunca cae a "Cargando…". */}
          {calendarQuery.isLoading && !calendarQuery.data && (
            <Card>Cargando calendario…</Card>
          )}
          {calendarQuery.isError && <Card>Error cargando calendario.</Card>}
          {calendarQuery.data && (
            // Dim opacity sutil mientras refetcha (Linear-style): el contenido
            // se ve un poco "esperando" sin desaparecer.
            <motion.div
              animate={{
                opacity:
                  calendarQuery.isFetching && !calendarQuery.isLoading
                    ? 0.6
                    : 1,
              }}
              transition={{ duration: 0.18 }}
              className="flex flex-col gap-4"
            >
              {activeBusId !== null && activeBus && (
                <MonthlyRateBanner
                  busId={activeBusId}
                  busAlias={activeBus.alias}
                  busColor={activeBusColor}
                  year={year}
                  month={month}
                  monthlyRate={calendarQuery.data.monthly_rate}
                />
              )}
              <CalendarGrid
                data={calendarQuery.data}
                selectedDay={selectedDay}
                onSelectDay={selectMonthDay}
                onOpenOverflow={openOverflow}
                busColor={busColorOr(
                  busesQuery.data?.find((b) => b.id === activeBusId)?.color ??
                    null,
                )}
                busAlias={
                  busesQuery.data?.find((b) => b.id === activeBusId)?.alias ??
                  ""
                }
              />
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <MonthNotesPanel data={calendarQuery.data} />
                <DailyNotesList data={calendarQuery.data} />
              </div>
            </motion.div>
          )}
        </div>

        {/* AnimatePresence necesario para que el slide-out al cerrar
            anime correctamente (sin él, el componente desmonta de golpe). */}
        <AnimatePresence>
          {detailFecha && calendarQuery.data && (
            <DayDetail
              data={calendarQuery.data}
              fecha={detailFecha}
              onClose={closeDetail}
            />
          )}
        </AnimatePresence>
      </div>

      {/* Modales con pattern `open` prop — ModalShell maneja entry/exit internamente.
          Para evitar query/state inútiles cuando estos modales están cerrados, los
          renderizamos solo cuando hay data (activeBusId/calendarQuery). Cuando se
          cierran, `open=false` dispara la animación de exit de ModalShell antes de
          que setTimeout / state update los desmonten. */}
      {activeBusId !== null && calendarQuery.data && (
        <TarifaModal
          open={tarifaModalOpen}
          busId={activeBusId}
          busAlias={calendarQuery.data.bus_alias}
          currentTarifa={calendarQuery.data.days.find((d) => d.tarifa_valor)?.tarifa_valor ?? null}
          year={year}
          month={month}
          onClose={() => setTarifaModalOpen(false)}
        />
      )}

      <DownloadReportModal
        open={downloadModalOpen}
        defaultBusId={activeBusId}
        year={year}
        onClose={() => setDownloadModalOpen(false)}
      />
    </>
  );
}

function BusTabs({
  buses,
  activeBusId,
  onChange,
  totals,
}: {
  buses: Bus[];
  activeBusId: number | null;
  onChange: (id: number) => void;
  totals: CalendarMonth["totals"] | undefined;
}) {
  return (
    // En mobile los totales bajan a su propia fila (basis-full) y los chips
    // de bus quedan arriba. `ml-auto` solo aplica en md+ para que en mobile
    // los totales no intenten flotar a la derecha (no caben).
    <div className="flex items-center gap-2 flex-wrap">
      {buses.map((b) => {
        const active = b.id === activeBusId;
        const busColor = busColorOr(b.color);
        // Chip activo pintado con el color del bus (background sólido + texto
        // blanco). Inactivo mantiene el border/bg neutrales pero el icono
        // usa el color del bus como marcador visual → padre reconoce el
        // bus incluso sin abrirlo.
        return (
          <button
            key={b.id}
            onClick={() => onChange(b.id)}
            style={
              active
                ? {
                    backgroundColor: busColor,
                    boxShadow: `0 0 0 3px ${busColorAlpha(busColor, 0.22)}`,
                  }
                : undefined
            }
            className={`relative flex items-center gap-2 px-3 sm:px-4 py-1.5 sm:py-2 rounded-md font-mono font-bold text-sm sm:text-base transition-all duration-200 pressable ${
              active
                ? "text-white"
                : "bg-surface text-fg-1 border border-line hover:border-brand-200 hover:bg-surface-2"
            }`}
          >
            <BusIcon
              size={17}
              style={active ? undefined : { color: busColor }}
              className={active ? "text-white/90" : undefined}
              strokeWidth={2.2}
            />
            {b.alias}
          </button>
        );
      })}
      {totals && (
        <div className="basis-full md:basis-auto md:ml-auto flex items-center gap-3 sm:gap-4 text-[12px] sm:text-[13px] font-semibold text-fg-2">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-worked" />
            <span className="font-extrabold text-ink text-base sm:text-lg font-mono tabular">
              {totals.dias_trabajados}
            </span>{" "}
            <span className="text-fg-3">trabajados</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-not-worked" />
            <span className="font-extrabold text-not-worked-strong text-base sm:text-lg font-mono tabular">
              {totals.dias_no_trabajados}
            </span>{" "}
            <span className="text-fg-3">no trabajados</span>
          </span>
        </div>
      )}
    </div>
  );
}

function CalendarGrid({
  data,
  selectedDay,
  onSelectDay,
  onOpenOverflow,
  busColor,
  busAlias,
}: {
  data: CalendarMonth;
  selectedDay: number | null;
  onSelectDay: (day: number | null) => void;
  /** Abre el detalle de un día de otro mes (relleno) SIN mover el calendario. */
  onOpenOverflow: (iso: string) => void;
  /** Hex color del bus activo — pinta el stripe superior y el chip con
   *  el alias. Ayuda al user (ramiro, viejo) a saber de un vistazo qué
   *  bus está viendo sin tener que fijarse en las tabs de arriba. */
  busColor: string;
  busAlias: string;
}) {
  const pad = padStart(data.year, data.month);
  const totalCells = pad + data.days.length;
  const endPad = (7 - (totalCells % 7)) % 7;

  // Días de relleno (otro mes) que completan la primera/última semana.
  // Los que vienen ANTES del 1 son leading; los de DESPUÉS, trailing.
  const firstIso = `${data.year}-${String(data.month).padStart(2, "0")}-01`;
  const overflow = data.overflow_days ?? [];
  const leadingDays = overflow.filter((d) => d.fecha < firstIso);
  const trailingDays = overflow.filter((d) => d.fecha > firstIso);

  const expensesByDay = useMemo(() => {
    const map = new Map<string, typeof data.expenses>();
    for (const e of data.expenses) {
      const arr = map.get(e.fecha) ?? [];
      arr.push(e);
      map.set(e.fecha, arr);
    }
    return map;
  }, [data.expenses]);

  const extrasByDay = useMemo(() => {
    const map = new Map<string, typeof data.extra_incomes>();
    for (const ei of data.extra_incomes) {
      const arr = map.get(ei.fecha) ?? [];
      arr.push(ei);
      map.set(ei.fecha, arr);
    }
    return map;
  }, [data.extra_incomes]);

  // Hoy en formato ISO para marcar la celda actual
  const todayIso = useMemo(() => {
    const t = TODAY;
    return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
  }, []);

  return (
    <div className="bg-surface rounded-[18px] border border-line shadow-1 overflow-hidden flex flex-col shrink-0">
      {/* Bus indicator bar — franja de color del bus + chip con alias.
          Es el ancla visual que le confirma al user qué bus está viendo:
          si mira el calendario sin pasar por las tabs, este stripe lo saca
          de la duda. Se pinta en block sólido con el color; el chip usa
          el mismo color con un tint más claro. */}
      {busAlias && (
        <div
          className="flex items-center justify-between gap-3 px-4 sm:px-5 py-2 border-b border-line"
          style={{
            backgroundColor: busColorAlpha(busColor, 0.08),
            borderTop: `3px solid ${busColor}`,
          }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className="w-6 h-6 rounded-md grid place-items-center flex-none"
              style={{
                backgroundColor: busColorAlpha(busColor, 0.2),
                color: busColor,
              }}
            >
              <BusIcon size={13} strokeWidth={2.4} />
            </span>
            <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.08em]">
              Viendo
            </span>
            <span
              className="font-mono font-extrabold text-[15px] lowercase tracking-tight truncate"
              style={{ color: busColor }}
            >
              {busAlias}
            </span>
          </div>
        </div>
      )}

      {/* Header de días — fondo muy sutil para diferenciarlo.
          Labels en mobile son 1 char (L/M/X/J/V/S/D) para no overflow celdas
          de ~50px. En sm+ vuelven a la versión completa (Lun/Mar/...). */}
      <div className="grid grid-cols-7 bg-bg-deep/40 border-b border-line">
        {DAY_LABELS.map((label) => (
          <div
            key={label}
            className="py-2 sm:py-3 text-center text-[10px] sm:text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]"
          >
            <span className="sm:hidden">{label.charAt(0)}</span>
            <span className="hidden sm:inline">{label}</span>
          </div>
        ))}
      </div>

      {/* AnimatePresence al cambiar de mes: las celdas hacen fade suave.
          Nota: NO usar flex-1 aquí — el grid debe crecer con su contenido
          natural (5-6 filas × ~96px). Si lo forzamos a fill-space, las filas
          se squeezean y se clipean con overflow-hidden del parent. */}
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={`${data.year}-${data.month}`}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
          className="grid grid-cols-7"
        >
          {leadingDays.length === pad
            ? leadingDays.map((od) => (
                <OverflowCell
                  key={od.fecha}
                  od={od}
                  todayIso={todayIso}
                  onClick={() => onOpenOverflow(od.fecha)}
                />
              ))
            : Array.from({ length: pad }).map((_, i) => (
                <div
                  key={`p-${i}`}
                  className="min-h-[64px] sm:min-h-[96px] border-r border-b border-line/50 bg-bg-deep/30"
                />
              ))}

          {data.days.map((day) => {
            const dayNum = Number(day.fecha.slice(-2));
            const isSelected = selectedDay === dayNum;
            const isToday = day.fecha === todayIso;
            const dayExpenses = expensesByDay.get(day.fecha) ?? [];
            const dayExtras = extrasByDay.get(day.fecha) ?? [];
            // Marca de agua por categoría: combustible (surtidor) y
            // sueldo (monedas). Se calcula acá porque cada gasto ya trae
            // su categoría — sin tocar el backend.
            const hasFuel = dayExpenses.some((e) => e.categoria === "combustible");
            const hasSalary = dayExpenses.some(
              (e) => e.categoria === "sueldo" || e.categoria === "adelanto_sueldo",
            );
            return (
              <DayCell
                key={day.fecha}
                day={day}
                dayNum={dayNum}
                isSelected={isSelected}
                isToday={isToday}
                expensesCount={dayExpenses.length}
                extrasCount={dayExtras.length}
                hasFuel={hasFuel}
                hasSalary={hasSalary}
                onClick={() => onSelectDay(isSelected ? null : dayNum)}
              />
            );
          })}

          {trailingDays.length === endPad
            ? trailingDays.map((od) => (
                <OverflowCell
                  key={od.fecha}
                  od={od}
                  todayIso={todayIso}
                  onClick={() => onOpenOverflow(od.fecha)}
                />
              ))
            : Array.from({ length: endPad }).map((_, i) => (
                <div
                  key={`e-${i}`}
                  className="min-h-[64px] sm:min-h-[96px] border-r border-b border-line/50 bg-bg-deep/30"
                />
              ))}
        </motion.div>
      </AnimatePresence>

      <TotalsBar totals={data.totals} />
    </div>
  );
}

function DayCell({
  day,
  dayNum,
  isSelected,
  isToday,
  expensesCount,
  extrasCount,
  hasFuel,
  hasSalary,
  dimmed = false,
  onClick,
}: {
  day: CalendarDay;
  dayNum: number;
  isSelected: boolean;
  isToday: boolean;
  expensesCount: number;
  extrasCount: number;
  hasFuel: boolean;
  hasSalary: boolean;
  /** Día de otro mes (relleno del grid): se muestra traslúcido. */
  dimmed?: boolean;
  onClick: () => void;
}) {
  const status = day.trabajado;
  // Palette tinted SUTIL en el background — antes era bg-worked-bg muy
  // saturado. Ahora un tint muy leve con border-l del color para señalar
  // status sin "gritar".
  const stripeColor =
    status === true
      ? "var(--worked)"
      : status === false
        ? "var(--not-worked)"
        : "transparent";
  const numberColor =
    status === true
      ? "text-worked-strong"
      : status === false
        ? "text-not-worked-strong"
        : isSelected
          ? "text-brand-500"
          : "text-ink";

  // Tinte suave por categoría (lo que pidió el papá: "pintar ligeramente
  // el día"). Va en el fondo — libre, porque el status trabajado/no va en
  // la stripe izquierda, no en el bg. El seleccionado siempre gana.
  //
  // Si el día tiene AMBOS (combustible + sueldo) partimos el fondo en
  // DIAGONAL: mitad teal (combustible) / mitad ámbar (sueldo), para que se
  // vean las dos cosas de un vistazo en vez de que el ámbar tape al teal.
  // El split va como `background-image` con alpha, así el `bg-surface` y el
  // `hover:bg-*` de abajo (background-color) se siguen viendo debajo.
  const hasBoth = hasFuel && hasSalary;
  const bgClass = isSelected
    ? "bg-brand-50 ring-2 ring-brand ring-inset"
    : hasBoth
      ? "bg-surface hover:bg-bg-deep/40"
      : hasSalary
        ? "bg-amber-500/10 hover:bg-amber-500/20"
        : hasFuel
          ? "bg-teal-500/[0.07] hover:bg-teal-500/[0.14]"
          : "bg-surface hover:bg-bg-deep/40";
  const splitBg =
    hasBoth && !isSelected
      ? "linear-gradient(120deg, rgba(20,184,166,0.12) 0%, rgba(20,184,166,0.12) 46%, rgba(245,158,11,0.16) 54%, rgba(245,158,11,0.16) 100%)"
      : undefined;

  return (
    <button
      onClick={onClick}
      style={{ backgroundImage: splitBg }}
      className={`relative min-h-[64px] sm:min-h-[96px] p-1.5 sm:p-2.5 border-r border-b border-line/50 text-left flex flex-col items-start gap-1 sm:gap-1.5 cursor-pointer transition-all duration-150 pressable group ${bgClass} ${
        dimmed ? "opacity-45 hover:opacity-80" : ""
      }`}
    >
      {/* Stripe vertical izquierda con el color del status — más sutil que
          un dot pero igual de informativo. */}
      {status !== null && (
        <span
          className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full"
          style={{ background: stripeColor }}
          aria-hidden
        />
      )}

      {/* Marca de agua de categoría — surtidor (combustible) y monedas
          (sueldo). Tenue y en la esquina para no competir con el número.
          Si hay ambas, se apilan. Usamos la paleta `teal` NATIVA de
          Tailwind (no `brand`, que al ser `var(--teal-400)` no admite el
          modificador de opacidad `/n`); el tono es el mismo petróleo. */}
      {(hasFuel || hasSalary) && (
        <div
          className="absolute right-1 bottom-1 flex items-center gap-1 pointer-events-none"
          aria-hidden
        >
          {hasFuel && (
            <Fuel className="w-5 h-5 sm:w-7 sm:h-7 text-teal-600/30" strokeWidth={1.75} />
          )}
          {hasSalary && (
            <Coins className="w-5 h-5 sm:w-7 sm:h-7 text-amber-500/30" strokeWidth={1.75} />
          )}
        </div>
      )}

      <div className="flex items-center justify-between w-full">
        {/* Número del día — si es HOY, viene con bg pill brand.
            En mobile el pill de "hoy" se achica (24px vs 28px). */}
        {isToday ? (
          <span className="font-mono font-bold text-sm sm:text-base w-6 h-6 sm:w-7 sm:h-7 rounded-full bg-brand text-white grid place-items-center -m-0.5 sm:-m-1 shadow-glow-brand">
            {dayNum}
          </span>
        ) : (
          <span className={`font-mono font-bold text-base sm:text-lg tabular ${numberColor}`}>
            {dayNum}
          </span>
        )}
      </div>

      {/* Counts abajo. En mobile son solo DOTS para no sobrecargar celdas
          de ~50px. En sm+ vuelven a ser chips con el número. */}
      {(expensesCount > 0 || extrasCount > 0) && (
        <div className="mt-auto flex items-center gap-1 sm:gap-1.5 flex-wrap text-[10px] font-bold">
          {expensesCount > 0 && (
            <>
              {/* Dot only (mobile) */}
              <span
                className="sm:hidden w-1.5 h-1.5 rounded-full bg-not-worked"
                aria-label={`${expensesCount} gasto${expensesCount === 1 ? "" : "s"}`}
              />
              {/* Chip with count (sm+) */}
              <span className="hidden sm:inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-pill bg-not-worked-bg text-not-worked-strong border border-not-worked/15 tabular">
                −{expensesCount}
              </span>
            </>
          )}
          {extrasCount > 0 && (
            <>
              <span
                className="sm:hidden w-1.5 h-1.5 rounded-full bg-worked"
                aria-label={`${extrasCount} ingreso${extrasCount === 1 ? "" : "s"} extra`}
              />
              <span className="hidden sm:inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-pill bg-worked-bg text-worked-strong border border-worked/15 tabular">
                +{extrasCount}
              </span>
            </>
          )}
        </div>
      )}
    </button>
  );
}

/** Celda de un día de OTRO mes que completa la semana. Traslúcida y
 *  clickeable: al tocarla, el calendario navega a su mes y la selecciona
 *  (así el papá edita ese día sin cambiar de mes a mano). Reutiliza DayCell
 *  con `dimmed`. */
function OverflowCell({
  od,
  todayIso,
  onClick,
}: {
  od: CalendarOverflowDay;
  todayIso: string;
  onClick: () => void;
}) {
  return (
    <DayCell
      day={{
        fecha: od.fecha,
        trabajado: od.trabajado,
        tarifa_id: null,
        tarifa_valor: od.tarifa_valor,
        notas: null,
        record_id: od.record_id,
      }}
      dayNum={Number(od.fecha.slice(-2))}
      isSelected={false}
      isToday={od.fecha === todayIso}
      expensesCount={od.expenses_count}
      extrasCount={od.extras_count}
      hasFuel={od.has_fuel}
      hasSalary={od.has_salary}
      dimmed
      onClick={onClick}
    />
  );
}

function TotalsBar({ totals }: { totals: CalendarMonth["totals"] }) {
  const liquidaNum = Number(totals.ganancia_liquida);
  const liquidaPositive = liquidaNum >= 0;
  const hasExtras = Number(totals.extra_incomes_total) > 0;

  return (
    // En mobile la leyenda queda arriba y los stats se distribuyen
    // entre 3 columnas iguales. En sm+ vuelven a flex con divider.
    <div className="px-4 sm:px-5 py-3 sm:py-3.5 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line bg-bg-deep/30">
      {/* Leyenda — color dots + labels (full-width en mobile, inline en sm+) */}
      <div className="flex items-center gap-3 sm:gap-4 text-[11px] font-medium text-fg-3 basis-full sm:basis-auto">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-worked" />
          Trabajó
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-not-worked" />
          No trabajó
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-no-record" />
          Sin registro
        </span>
      </div>

      {/* Totales: en mobile grid 3-col (sin dividers, padding interno),
          en sm+ flex con dividers reales como antes. */}
      <div className="basis-full sm:basis-auto sm:ml-auto grid grid-cols-3 gap-2 sm:gap-0 sm:flex sm:flex-wrap sm:items-center sm:gap-x-5 sm:gap-y-2">
        <MiniStat
          eyebrow="Ingresos"
          value={totals.ganancia_bruta_total}
          tooltip={
            hasExtras
              ? `Tarifa ${formatSoles(totals.ganancia_bruta_tarifa)} + extras ${formatSoles(totals.extra_incomes_total)}`
              : undefined
          }
        />
        <div className="hidden sm:block w-px h-7 bg-line-2" />
        <MiniStat
          eyebrow="Gastos"
          value={totals.total_gastos}
          colorClass="text-not-worked-strong"
        />
        <div className="hidden sm:block w-px h-7 bg-line-2" />
        <MiniStat
          eyebrow="Ganancia"
          value={totals.ganancia_liquida}
          colorClass={
            liquidaPositive ? "text-worked-strong" : "text-not-worked-strong"
          }
          bold
        />
      </div>
    </div>
  );
}

function MiniStat({
  eyebrow,
  value,
  colorClass = "text-ink",
  bold = false,
  tooltip,
}: {
  eyebrow: string;
  value: string | number;
  colorClass?: string;
  bold?: boolean;
  tooltip?: string;
}) {
  return (
    <div className="flex flex-col" title={tooltip}>
      <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.06em]">
        {eyebrow}
      </span>
      <span
        className={`font-mono tabular ${
          bold ? "font-extrabold text-base" : "font-bold text-[15px]"
        } ${colorClass}`}
      >
        {formatSoles(value)}
      </span>
    </div>
  );
}

