import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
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
          <div className="flex items-center gap-1.5">
            {/* Navegación de AÑO */}
            <IconButton
              icon={<ChevronLeft size={18} />}
              onClick={goPrevYear}
              ariaLabel="Año anterior"
            />
            <span className="font-mono font-bold text-base min-w-[60px] text-center text-ink">
              {year}
            </span>
            <IconButton
              icon={<ChevronRight size={18} />}
              onClick={goNextYear}
              ariaLabel="Año siguiente"
            />

            <div className="w-px h-6 bg-line mx-1.5" />

            {/* Navegación de MES */}
            <IconButton
              icon={<ChevronLeft size={18} />}
              onClick={goPrevMonth}
              ariaLabel="Mes anterior"
            />
            <span className="font-semibold text-sm min-w-[100px] text-center text-fg-1">
              {MONTH_NAMES_ES[month - 1]}
            </span>
            <IconButton
              icon={<ChevronRight size={18} />}
              onClick={goNextMonth}
              ariaLabel="Mes siguiente"
            />

            {/* Botón Hoy — solo si NO estamos en el mes actual */}
            {!isCurrentMonth && (
              <Button
                variant="secondary"
                icon={<CalendarDays size={14} />}
                onClick={goToday}
                className="!h-9 !px-2.5 !text-xs ml-1"
              >
                Hoy
              </Button>
            )}

            <div className="w-px h-7 bg-line mx-2" />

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
          {/* Anchor visual: mes y año GRANDES para ubicarse rápido */}
          <div className="flex items-baseline gap-3 pb-3 border-b border-line">
            <h2 className="text-[32px] font-bold text-ink leading-none tracking-tight">
              {MONTH_NAMES_ES[month - 1]}
            </h2>
            <span className="text-[32px] font-mono font-extrabold text-brand leading-none">
              {year}
            </span>
            {isCurrentMonth && (
              <span className="ml-1 text-[11px] font-bold text-brand uppercase tracking-wider bg-brand-50 px-2 py-0.5 rounded-pill">
                Hoy
              </span>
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

          {calendarQuery.isLoading && <Card>Cargando calendario…</Card>}
          {calendarQuery.isError && <Card>Error cargando calendario.</Card>}
          {calendarQuery.data && (
            <>
              <CalendarGrid
                data={calendarQuery.data}
                selectedDay={selectedDay}
                onSelectDay={setSelectedDay}
              />
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <MonthNotesPanel data={calendarQuery.data} />
                <DailyNotesList data={calendarQuery.data} />
              </div>
            </>
          )}
        </div>

        {selectedDay && calendarQuery.data && (
          <DayDetail
            data={calendarQuery.data}
            day={selectedDay}
            onClose={() => setSelectedDay(null)}
          />
        )}
      </div>

      {tarifaModalOpen && activeBusId !== null && calendarQuery.data && (
        <TarifaModal
          busId={activeBusId}
          busAlias={calendarQuery.data.bus_alias}
          currentTarifa={calendarQuery.data.days.find((d) => d.tarifa_valor)?.tarifa_valor ?? null}
          year={year}
          month={month}
          onClose={() => setTarifaModalOpen(false)}
        />
      )}

      {downloadModalOpen && (
        <DownloadReportModal
          defaultBusId={activeBusId}
          year={year}
          onClose={() => setDownloadModalOpen(false)}
        />
      )}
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
    <div className="flex items-center gap-1.5">
      {buses.map((b) => {
        const active = b.id === activeBusId;
        return (
          <button
            key={b.id}
            onClick={() => onChange(b.id)}
            className={`flex items-center gap-2 px-5 py-2.5 rounded-md border-none cursor-pointer font-mono font-bold text-base transition-all ${
              active
                ? "bg-ink text-white shadow-2"
                : "bg-surface text-fg-1 shadow-1 hover:bg-surface-2"
            }`}
          >
            <BusIcon
              size={18}
              className={active ? "text-brand-200" : "text-brand"}
            />
            {b.alias}
          </button>
        );
      })}
      {totals && (
        <div className="ml-auto flex gap-4 text-[13px] font-semibold text-fg-2">
          <span>
            <span className="font-extrabold text-ink text-lg font-mono">
              {totals.dias_trabajados}
            </span>{" "}
            trabajados
          </span>
          <span>
            <span className="font-extrabold text-not-worked-strong text-lg font-mono">
              {totals.dias_no_trabajados}
            </span>{" "}
            no trabajados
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

  return (
    <Card padding="p-0" className="flex-1 flex flex-col">
      <div className="grid grid-cols-7 border-b border-line">
        {DAY_LABELS.map((label) => (
          <div
            key={label}
            className="py-3.5 text-center text-[13px] font-bold text-fg-3 uppercase tracking-[0.04em]"
          >
            {label}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-7 flex-1">
        {Array.from({ length: pad }).map((_, i) => (
          <div
            key={`p-${i}`}
            className="min-h-[90px] border-r border-b border-line bg-bg-deep"
          />
        ))}

        {data.days.map((day) => {
          const dayNum = Number(day.fecha.slice(-2));
          const isSelected = selectedDay === dayNum;
          const dayExpenses = expensesByDay.get(day.fecha) ?? [];
          const dayExtras = extrasByDay.get(day.fecha) ?? [];
          return (
            <DayCell
              key={day.fecha}
              day={day}
              dayNum={dayNum}
              isSelected={isSelected}
              expensesCount={dayExpenses.length}
              extrasCount={dayExtras.length}
              onClick={() => onSelectDay(isSelected ? null : dayNum)}
            />
          );
        })}

        {Array.from({ length: endPad }).map((_, i) => (
          <div
            key={`e-${i}`}
            className="min-h-[90px] border-r border-b border-line bg-bg-deep"
          />
        ))}
      </div>

      <TotalsBar totals={data.totals} />
    </Card>
  );
}

function DayCell({
  day,
  dayNum,
  isSelected,
  expensesCount,
  extrasCount,
  onClick,
}: {
  day: CalendarDay;
  dayNum: number;
  isSelected: boolean;
  expensesCount: number;
  extrasCount: number;
  onClick: () => void;
}) {
  const status = day.trabajado;
  const palette =
    status === true
      ? { bg: "bg-worked-bg", fg: "text-worked-strong", dot: "bg-worked", label: "Trabajó" }
      : status === false
        ? {
            bg: "bg-not-worked-bg",
            fg: "text-not-worked-strong",
            dot: "bg-not-worked",
            label: "No trabajó",
          }
        : { bg: "", fg: "text-fg-3", dot: "", label: "" };

  return (
    <button
      onClick={onClick}
      className={`min-h-[90px] p-2.5 border-r border-b border-line bg-surface text-left flex flex-col items-start gap-1.5 cursor-pointer transition-colors ${
        isSelected ? "bg-brand-50 outline outline-2 outline-brand -outline-offset-2" : "hover:bg-surface-2"
      }`}
    >
      <div className="flex items-center justify-between w-full">
        <span
          className={`font-mono font-bold text-lg ${
            isSelected ? "text-brand-500" : "text-ink"
          }`}
        >
          {dayNum}
        </span>
        {status !== null && <span className={`w-2.5 h-2.5 rounded-full ${palette.dot}`} />}
      </div>
      {status !== null && (
        <span className={`text-[11px] font-semibold ${palette.fg}`}>{palette.label}</span>
      )}
      {(expensesCount > 0 || extrasCount > 0) && (
        <div className="text-[11px] font-medium mt-auto flex flex-col gap-0.5">
          {expensesCount > 0 && (
            <span className="text-not-worked-strong">
              −{expensesCount} {expensesCount === 1 ? "gasto" : "gastos"}
            </span>
          )}
          {extrasCount > 0 && (
            <span className="text-worked-strong">
              +{extrasCount} {extrasCount === 1 ? "ingreso" : "ingresos"}
            </span>
          )}
        </div>
      )}
    </button>
  );
}

function TotalsBar({ totals }: { totals: CalendarMonth["totals"] }) {
  return (
    <div className="px-5 py-3 flex flex-wrap gap-5 text-xs text-fg-3 border-t border-line items-center">
      <span className="inline-flex items-center gap-1.5">
        <span className="w-2.5 h-2.5 rounded-full bg-worked" />
        Trabajó
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="w-2.5 h-2.5 rounded-full bg-not-worked" />
        No trabajó
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="w-2.5 h-2.5 rounded-full bg-no-record" />
        Sin registro
      </span>

      <span className="ml-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]">
        <span>
          Ganancia:{" "}
          <strong className="font-mono text-ink">{formatSoles(totals.ganancia_liquida)}</strong>
        </span>
        <span className="text-line-2">|</span>
        <span>
          Bruta: <strong className="font-mono">{formatSoles(totals.ganancia_bruta_total)}</strong>
          {Number(totals.extra_incomes_total) > 0 && (
            <span className="text-fg-3 text-[11px] ml-1">
              (tarifa {formatSoles(totals.ganancia_bruta_tarifa)} + extras{" "}
              {formatSoles(totals.extra_incomes_total)})
            </span>
          )}
        </span>
        <span className="text-line-2">|</span>
        <span>
          Gastos:{" "}
          <strong className="font-mono text-not-worked-strong">
            {formatSoles(totals.total_gastos)}
          </strong>
        </span>
      </span>
    </div>
  );
}

