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

export interface ExtraIncome {
  id: number;
  bus_id: number;
  fecha: string;
  descripcion: string;
  monto: string;
  created_by: string;
}

export interface ExtraIncomeCreate {
  bus_id: number;
  fecha: string;
  descripcion: string;
  monto: string;
  created_by?: string;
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
  ganancia_bruta_tarifa: string;
  extra_incomes_total: string;
  ganancia_bruta_total: string;
  perdida_potencial: string;
  total_gastos: string;
  ganancia_liquida: string;
}

export interface CalendarMonth {
  bus_id: number;
  bus_alias: string;
  year: number;
  month: number;
  days: CalendarDay[];
  expenses: Expense[];
  expenses_by_category: CalendarExpenseGroup[];
  extra_incomes: ExtraIncome[];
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
  ganancia_bruta: string;
  total_gastos: string;
  ganancia_liquida: string;
}

export interface DashboardCategoryBreakdown {
  categoria: ExpenseCategory;
  total: string;
  count: number;
}

export interface DashboardRanking {
  most_worked_bus_id: number | null;
  least_worked_bus_id: number | null;
  most_profitable_bus_id: number | null;
  least_profitable_bus_id: number | null;
}

export interface DashboardTotals {
  ganancia_bruta: string;
  gastos_por_bus: string;
  gastos_generales: string;
  total_gastos: string;
  ganancia_liquida: string;
  dias_trabajados: number;
  dias_no_trabajados: number;
  dias_sin_registro: number;
}

export interface DashboardSummary {
  desde: string;
  hasta: string;
  buses: DashboardBus[];
  totals: DashboardTotals;
  expenses_by_category: DashboardCategoryBreakdown[];
  ranking: DashboardRanking;
}

export interface TrendPoint {
  year: number;
  month: number;
  ganancia_bruta: string;
  total_gastos: string;
  ganancia_liquida: string;
  dias_trabajados: number;
}

export interface DashboardTrend {
  points: TrendPoint[];
}

export interface ProjectionPoint {
  year: number;
  month: number;
  ganancia_bruta_estimada: string;
  total_gastos_estimado: string;
  ganancia_liquida_estimada: string;
}

export interface DashboardProjection {
  lookback_months: number;
  months_ahead: number;
  avg_ganancia_bruta: string;
  avg_total_gastos: string;
  avg_ganancia_liquida: string;
  points: ProjectionPoint[];
}

export interface CajaChicaBusBreakdown {
  bus_id: number;
  alias: string;
  avg_monthly_expenses: string;
}

export interface DashboardCajaChica {
  lookback_months: number;
  months_to_cover: number;
  avg_monthly_expenses: string;
  avg_monthly_expenses_por_bus: string;
  avg_monthly_expenses_generales: string;
  recommended_reserve: string;
  breakdown: CajaChicaBusBreakdown[];
}

export interface YoYMonthPoint {
  month: number;
  current_ganancia_bruta: string;
  current_total_gastos: string;
  current_ganancia_liquida: string;
  current_dias_trabajados: number;
  previous_ganancia_bruta: string;
  previous_total_gastos: string;
  previous_ganancia_liquida: string;
  previous_dias_trabajados: number;
}

export interface DashboardYearOverYear {
  current_year: number;
  previous_year: number;
  points: YoYMonthPoint[];
}

// === Chat ===

export type MessageRole = "user" | "assistant" | "tool" | "system";

export interface ToolCallSummary {
  name: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: MessageRole;
  content: string | null;
  tool_calls: ToolCallSummary[] | null;
  tool_call_id: string | null;
  name: string | null;
  model: string | null;
  tokens_prompt: number | null;
  tokens_completion: number | null;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string | null;
  last_message_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

// Mensajes del WebSocket — cliente y servidor
export type ClientWsMessage = {
  type: "user_message";
  conversation_id: number | null;
  content: string;
};

export type ServerWsMessage =
  | { type: "ack"; conversation_id: number }
  | { type: "assistant_ack"; content: string }
  | {
      type: "tool_call";
      name: string;
      args: Record<string, unknown>;
      result: Record<string, unknown>;
    }
  | { type: "assistant_message"; message_id: number; content: string }
  | { type: "error"; message: string };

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
