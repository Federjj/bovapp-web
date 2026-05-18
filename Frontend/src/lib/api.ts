import type {
  Bus,
  BusCreate,
  BusUpdate,
  CalendarMonth,
  Conversation,
  ConversationDetail,
  DailyRecord,
  DailyRecordCreate,
  DailyRecordUpdate,
  DashboardCajaChica,
  DashboardProjection,
  DashboardSummary,
  DashboardTrend,
  DashboardYearOverYear,
  Expense,
  ExpenseCreate,
  ExtraIncome,
  ExtraIncomeCreate,
  MonthlyNoteUpsert,
  TarifaChangeRequest,
  TarifaChangeResponse,
} from "./types";

const API_BASE = "/api";

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${res.statusText}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  listBuses: () => http<Bus[]>("/buses"),
  createBus: (payload: BusCreate) =>
    http<Bus>("/buses", { method: "POST", body: JSON.stringify(payload) }),
  updateBus: (id: number, payload: BusUpdate) =>
    http<Bus>(`/buses/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteBus: (id: number) => http<void>(`/buses/${id}`, { method: "DELETE" }),

  getCalendar: (busId: number, year: number, month: number) =>
    http<CalendarMonth>(`/calendar?bus_id=${busId}&year=${year}&month=${month}`),

  createRecord: (payload: DailyRecordCreate) =>
    http<DailyRecord>("/records", { method: "POST", body: JSON.stringify(payload) }),
  updateRecord: (id: number, payload: DailyRecordUpdate) =>
    http<DailyRecord>(`/records/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  createExpense: (payload: ExpenseCreate) =>
    http<Expense>("/expenses", { method: "POST", body: JSON.stringify(payload) }),
  deleteExpense: (id: number) => http<void>(`/expenses/${id}`, { method: "DELETE" }),

  createExtraIncome: (payload: ExtraIncomeCreate) =>
    http<ExtraIncome>("/extra-incomes", { method: "POST", body: JSON.stringify(payload) }),
  deleteExtraIncome: (id: number) =>
    http<void>(`/extra-incomes/${id}`, { method: "DELETE" }),

  upsertMonthlyNote: (payload: MonthlyNoteUpsert) =>
    http<{ id: number; contenido: string }>("/monthly-notes", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  changeTarifa: (payload: TarifaChangeRequest) =>
    http<TarifaChangeResponse>("/tarifas/change", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDashboard: (desde: string, hasta: string, busIds?: number[] | null) => {
    const params = new URLSearchParams({ desde, hasta });
    if (busIds && busIds.length > 0) params.set("bus_ids", busIds.join(","));
    return http<DashboardSummary>(`/dashboard?${params.toString()}`);
  },
  getDashboardTrend: (months = 12, busIds?: number[] | null) => {
    const params = new URLSearchParams({ months: String(months) });
    if (busIds && busIds.length > 0) params.set("bus_ids", busIds.join(","));
    return http<DashboardTrend>(`/dashboard/trend?${params.toString()}`);
  },
  getDashboardProjection: (
    monthsAhead = 3,
    lookback = 6,
    busIds?: number[] | null
  ) => {
    const params = new URLSearchParams({
      months_ahead: String(monthsAhead),
      lookback: String(lookback),
    });
    if (busIds && busIds.length > 0) params.set("bus_ids", busIds.join(","));
    return http<DashboardProjection>(`/dashboard/projection?${params.toString()}`);
  },
  getCajaChica: (
    monthsToCover = 3,
    lookback = 6,
    busIds?: number[] | null
  ) => {
    const params = new URLSearchParams({
      months_to_cover: String(monthsToCover),
      lookback: String(lookback),
    });
    if (busIds && busIds.length > 0) params.set("bus_ids", busIds.join(","));
    return http<DashboardCajaChica>(`/dashboard/caja-chica?${params.toString()}`);
  },
  getYearOverYear: (year?: number | null, busIds?: number[] | null) => {
    const params = new URLSearchParams();
    if (year) params.set("year", String(year));
    if (busIds && busIds.length > 0) params.set("bus_ids", busIds.join(","));
    const qs = params.toString();
    return http<DashboardYearOverYear>(
      `/dashboard/year-over-year${qs ? `?${qs}` : ""}`
    );
  },

  yearlyReportUrl: (busId: number, year: number) =>
    `${API_BASE}/reports/download?bus_id=${busId}&year=${year}`,
  yearlyReportZipUrl: (busIds: number[], year: number) =>
    `${API_BASE}/reports/download-zip?bus_ids=${busIds.join(",")}&year=${year}`,

  // ─── Chat / Conversations ───
  listConversations: () => http<Conversation[]>("/conversations"),
  getConversation: (id: number) => http<ConversationDetail>(`/conversations/${id}`),
  deleteConversation: (id: number) =>
    http<void>(`/conversations/${id}`, { method: "DELETE" }),
  createConversation: (title?: string | null) =>
    http<Conversation>("/conversations", {
      method: "POST",
      body: JSON.stringify({ title: title ?? null }),
    }),
};
