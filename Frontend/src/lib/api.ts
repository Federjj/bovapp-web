import type {
  Bus,
  BusCreate,
  BusUpdate,
  CalendarMonth,
  DailyRecord,
  DailyRecordCreate,
  DailyRecordUpdate,
  DashboardMonth,
  Expense,
  ExpenseCreate,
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

  getDashboard: (year: number, month: number) =>
    http<DashboardMonth>(`/dashboard?year=${year}&month=${month}`),
};
