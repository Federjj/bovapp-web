export type ExpenseCategory =
  | "llantas"
  | "combustible"
  | "sueldo"
  | "mantenimiento"
  | "repuestos"
  | "soat_seguro"
  | "peaje"
  | "otro";

export interface Bus {
  id: number;
  placa: string;
  alias: string;
  modelo: string | null;
}

export interface BusCreate {
  placa: string;
  alias: string;
  modelo?: string | null;
}

export interface BusUpdate {
  placa?: string;
  alias?: string;
  modelo?: string | null;
}

export interface Expense {
  id: number;
  bus_id: number | null;
  fecha: string;
  descripcion: string;
  monto: string;
  categoria: ExpenseCategory;
  created_by: string;
}

export interface CalendarDay {
  fecha: string;
  trabajado: boolean | null;
  tarifa_id: number | null;
  tarifa_valor: string | null;
  notas: string | null;
  record_id: number | null;
}

export interface CalendarExpenseGroup {
  categoria: ExpenseCategory;
  total: string;
  count: number;
}

export interface CalendarTotals {
  dias_trabajados: number;
  dias_no_trabajados: number;
  dias_sin_registro: number;
  ingresos: string;
  perdida_potencial: string;
  total_gastos: string;
  ganancia_neta: string;
}

export interface CalendarMonth {
  bus_id: number;
  bus_alias: string;
  year: number;
  month: number;
  days: CalendarDay[];
  expenses: Expense[];
  expenses_by_category: CalendarExpenseGroup[];
  totals: CalendarTotals;
  monthly_note: string | null;
}

export interface MonthlyNoteUpsert {
  bus_id: number;
  year: number;
  month: number;
  contenido: string;
}

export interface Tarifa {
  id: number;
  bus_id: number;
  valor: string;
  fecha_inicio: string;
  fecha_fin: string | null;
}

export interface TarifaChangeRequest {
  bus_id: number;
  fecha_inicio: string;
  fecha_fin: string | null;
  nuevo_valor: string;
}

export interface TarifaChangeResponse {
  tarifa: Tarifa;
  affected_records: number;
  modified_tarifas: number;
  deleted_tarifas: number;
}

export interface DashboardBus {
  bus_id: number;
  alias: string;
  placa: string;
  dias_trabajados: number;
  dias_no_trabajados: number;
  dias_sin_registro: number;
  ingresos: string;
  total_gastos: string;
  ganancia_neta: string;
}

export interface DashboardTotals {
  ingresos: string;
  gastos_por_bus: string;
  gastos_generales: string;
  total_gastos: string;
  ganancia_neta: string;
  dias_trabajados: number;
  dias_no_trabajados: number;
}

export interface DashboardMonth {
  year: number;
  month: number;
  buses: DashboardBus[];
  totals: DashboardTotals;
}

export interface DailyRecord {
  id: number;
  bus_id: number;
  fecha: string;
  trabajado: boolean;
  tarifa_aplicada_id: number | null;
  notas: string | null;
  created_by: string;
}

export interface DailyRecordCreate {
  bus_id: number;
  fecha: string;
  trabajado: boolean;
  tarifa_aplicada_id?: number | null;
  notas?: string | null;
  created_by?: string;
}

export interface DailyRecordUpdate {
  trabajado?: boolean;
  tarifa_aplicada_id?: number | null;
  notas?: string | null;
}

export interface ExpenseCreate {
  bus_id?: number | null;
  fecha: string;
  descripcion: string;
  monto: string;
  categoria: ExpenseCategory;
  created_by?: string;
}
