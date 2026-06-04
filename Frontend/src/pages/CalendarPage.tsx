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
} from "lucide-react";
import { api } from "@/lib/api";
import type { Bus, CalendarDay, CalendarMonth } from "@/lib/types";
import { formatSoles, padStart } from "@/lib/format";
import TopBar from "@/components/TopBar";
import { Button, Card, IconButton } from "@/components/ui";
import DayDetail from "@/components/calendar/DayDetail";
import DownloadReportModal from "@/components/calendar/DownloadReportModal";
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
  const [tarifaModalOpen, setTarifaModalOpen] = useState(false);
  const [downloadModalOpen, setDownloadModalOpen] = useState(false);

  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const activeBusId =
    busId ?? (busesQuery.data && busesQuery.data.length > 0 ? busesQuery.data[0].id : null);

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
    if (month === 1) {
      setYear((y) => y - 1);
      setMonth(12);
    } else {
      setMonth((m) => m - 1);
    }
  };
  const goNextMonth = () => {
    setSelectedDay(null);
    if (month === 12) {
      setYear((y) => y + 1);
      setMonth(1);
    } else {
      setMonth((m) => m + 1);
    }
  };
  const goPrevYear = () => {
    setSelectedDay(null);
    setYear((y) => y - 1);
  };
  const goNextYear = () => {
    setSelectedDay(null);
    setYear((y) => y + 1);
  };
  const goToday = () => {
    setSelectedDay(null);
    setYear(TODAY.getFullYear());
    setMonth(TODAY.getMonth() + 1);
  };

  const isCurrentMonth =
    year === TODAY.getFullYear() && month === TODAY.getMonth() + 1;

  return (
    <>
      <TopBar
        eyebrow="Sección"
        title="Calendario"
        action={
          <div className="flex items-center gap-2">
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
        }
      />

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 p-7 overflow-auto flex flex-col gap-5">
          {/* Anchor visual: mes + año GRANDES para ubicarse rápido en el scroll.
              AnimatePresence + key={month-year} hace que cambiar de mes
              transicione suave (no snap brusco). */}
          <div className="flex items-baseline gap-3 pb-3 border-b border-line/60">
            <AnimatePresence mode="wait" initial={false}>
              <motion.h2
                key={`${year}-${month}`}
                initial={{ opacity: 0, x: 12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -12 }}
                transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
                className="text-[34px] font-bold text-ink leading-none tracking-tightest"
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
                className="text-[34px] font-mono font-extrabold text-brand leading-none tabular"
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
              className="flex flex-col gap-5"
            >
              <CalendarGrid
                data={calendarQuery.data}
                selectedDay={selectedDay}
                onSelectDay={setSelectedDay}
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
          {selectedDay && calendarQuery.data && (
            <DayDetail
              data={calendarQuery.data}
              day={selectedDay}
              onClose={() => setSelectedDay(null)}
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
    <div className="flex items-center gap-2 flex-wrap">
      {buses.map((b) => {
        const active = b.id === activeBusId;
        return (
          <button
            key={b.id}
            onClick={() => onChange(b.id)}
            className={`relative flex items-center gap-2 px-4 py-2 rounded-md font-mono font-bold text-base transition-all duration-200 pressable ${
              active
                ? "bg-brand text-white shadow-glow-brand"
                : "bg-surface text-fg-1 border border-line hover:border-brand-200 hover:bg-surface-2"
            }`}
          >
            <BusIcon
              size={17}
              className={active ? "text-white/85" : "text-brand"}
              strokeWidth={2.2}
            />
            {b.alias}
          </button>
        );
      })}
      {totals && (
        <div className="ml-auto flex items-center gap-4 text-[13px] font-semibold text-fg-2">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-worked" />
            <span className="font-extrabold text-ink text-lg font-mono tabular">
              {totals.dias_trabajados}
            </span>{" "}
            <span className="text-fg-3">trabajados</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-not-worked" />
            <span className="font-extrabold text-not-worked-strong text-lg font-mono tabular">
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
}: {
  data: CalendarMonth;
  selectedDay: number | null;
  onSelectDay: (day: number | null) => void;
}) {
  const pad = padStart(data.year, data.month);
  const totalCells = pad + data.days.length;
  const endPad = (7 - (totalCells % 7)) % 7;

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
      {/* Header de días — fondo muy sutil para diferenciarlo */}
      <div className="grid grid-cols-7 bg-bg-deep/40 border-b border-line">
        {DAY_LABELS.map((label) => (
          <div
            key={label}
            className="py-3 text-center text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]"
          >
            {label}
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
          {Array.from({ length: pad }).map((_, i) => (
            <div
              key={`p-${i}`}
              className="min-h-[96px] border-r border-b border-line/50 bg-bg-deep/30"
            />
          ))}

          {data.days.map((day) => {
            const dayNum = Number(day.fecha.slice(-2));
            const isSelected = selectedDay === dayNum;
            const isToday = day.fecha === todayIso;
            const dayExpenses = expensesByDay.get(day.fecha) ?? [];
            const dayExtras = extrasByDay.get(day.fecha) ?? [];
            return (
              <DayCell
                key={day.fecha}
                day={day}
                dayNum={dayNum}
                isSelected={isSelected}
                isToday={isToday}
                expensesCount={dayExpenses.length}
                extrasCount={dayExtras.length}
                onClick={() => onSelectDay(isSelected ? null : dayNum)}
              />
            );
          })}

          {Array.from({ length: endPad }).map((_, i) => (
            <div
              key={`e-${i}`}
              className="min-h-[96px] border-r border-b border-line/50 bg-bg-deep/30"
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
  onClick,
}: {
  day: CalendarDay;
  dayNum: number;
  isSelected: boolean;
  isToday: boolean;
  expensesCount: number;
  extrasCount: number;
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

  return (
    <button
      onClick={onClick}
      className={`relative min-h-[96px] p-2.5 border-r border-b border-line/50 text-left flex flex-col items-start gap-1.5 cursor-pointer transition-all duration-150 pressable group ${
        isSelected
          ? "bg-brand-50 ring-2 ring-brand ring-inset"
          : "bg-surface hover:bg-bg-deep/40"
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

      <div className="flex items-center justify-between w-full">
        {/* Número del día — si es HOY, viene con bg pill brand */}
        {isToday ? (
          <span className="font-mono font-bold text-base w-7 h-7 rounded-full bg-brand text-white grid place-items-center -m-1 shadow-glow-brand">
            {dayNum}
          </span>
        ) : (
          <span className={`font-mono font-bold text-lg tabular ${numberColor}`}>
            {dayNum}
          </span>
        )}
      </div>

      {/* Counts abajo: indicador chico tipo chip */}
      {(expensesCount > 0 || extrasCount > 0) && (
        <div className="text-[10px] font-bold mt-auto flex items-center gap-1.5 flex-wrap">
          {expensesCount > 0 && (
            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-pill bg-not-worked-bg text-not-worked-strong border border-not-worked/15 tabular">
              −{expensesCount}
            </span>
          )}
          {extrasCount > 0 && (
            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-pill bg-worked-bg text-worked-strong border border-worked/15 tabular">
              +{extrasCount}
            </span>
          )}
        </div>
      )}
    </button>
  );
}

function TotalsBar({ totals }: { totals: CalendarMonth["totals"] }) {
  const liquidaNum = Number(totals.ganancia_liquida);
  const liquidaPositive = liquidaNum >= 0;
  const hasExtras = Number(totals.extra_incomes_total) > 0;

  return (
    <div className="px-5 py-3.5 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line bg-bg-deep/30">
      {/* Leyenda — color dots + labels */}
      <div className="flex items-center gap-4 text-[11px] font-medium text-fg-3">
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

      {/* Totales como mini-stats — separados por divider real, no pipes.
          Cada stat: eyebrow + monto big. Mismo lenguaje que las stat cards
          del Dashboard (ProjectionStat). */}
      <div className="ml-auto flex flex-wrap items-center gap-x-5 gap-y-2">
        <MiniStat
          eyebrow="Ingresos"
          value={totals.ganancia_bruta_total}
          tooltip={
            hasExtras
              ? `Tarifa ${formatSoles(totals.ganancia_bruta_tarifa)} + extras ${formatSoles(totals.extra_incomes_total)}`
              : undefined
          }
        />
        <div className="w-px h-7 bg-line-2" />
        <MiniStat
          eyebrow="Gastos"
          value={totals.total_gastos}
          colorClass="text-not-worked-strong"
        />
        <div className="w-px h-7 bg-line-2" />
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

