import { getCsrfToken, triggerUnauthorized } from "./authState";
import type {
  AuthUser,
  BusinessProfile,
  BusinessProfileUpdate,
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
  ExportPreviewResponse,
  LoginRequest,
  LoginResponse,
  MonthlyNoteUpsert,
  RegisterRequest,
  SlidePreviewMeta,
  TarifaChangeRequest,
  TarifaChangeResponse,
  UploadInfo,
} from "./types";

const API_BASE = "/api";

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

/**
 * Wrapper de fetch que:
 * - Manda cookies (`credentials: include`) en cada request.
 * - Para mutations: agrega el header `X-CSRF-Token` con el token del authState.
 * - Si la respuesta es 401: dispara `triggerUnauthorized()` (el AuthProvider hace
 *   logout local + redirect a /login) y tira excepción para que el caller no
 *   procese una respuesta inválida.
 */
async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (MUTATING_METHODS.has(method)) {
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    ...init,
    headers,
  });

  if (res.status === 401) {
    triggerUnauthorized();
    throw new Error("401 Sin sesión");
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${res.statusText}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Multipart helper para uploads (sin Content-Type — el browser lo arma). */
async function httpForm<T>(path: string, formData: FormData, method = "POST"): Promise<T> {
  const headers: Record<string, string> = {};
  if (MUTATING_METHODS.has(method)) {
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers,
    body: formData,
  });
  if (res.status === 401) {
    triggerUnauthorized();
    throw new Error("401 Sin sesión");
  }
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

  // ─── BusinessProfile (Mi empresa) ───
  getBusinessProfile: () => http<BusinessProfile>("/business/profile"),
  updateBusinessProfile: (payload: BusinessProfileUpdate) =>
    http<BusinessProfile>("/business/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  uploadBusinessLogo: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return httpForm<BusinessProfile>("/business/profile/logo", fd);
  },
  deleteBusinessLogo: () =>
    http<void>("/business/profile/logo", { method: "DELETE" }),
  businessLogoUrl: () => `${API_BASE}/business/profile/logo`,
  uploadBusinessLetterhead: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return httpForm<BusinessProfile>("/business/profile/letterhead", fd);
  },
  deleteBusinessLetterhead: () =>
    http<void>("/business/profile/letterhead", { method: "DELETE" }),
  businessLetterheadUrl: () => `${API_BASE}/business/profile/letterhead`,
  listRegimenes: () => http<{ options: string[] }>("/business/regimenes"),

  // ─── Uploads de archivos para el chat (PDFs) ───
  uploadPdf: (file: File): Promise<UploadInfo> => {
    const fd = new FormData();
    fd.append("file", file);
    return httpForm<UploadInfo>("/uploads/pdf", fd);
  },
  deleteUpload: (fileId: string) =>
    http<void>(`/uploads/${fileId}`, { method: "DELETE" }),

  // ─── Slide previews (modo Slides del chat) ───
  getSlidePreview: (previewId: string) =>
    http<SlidePreviewMeta>(`/slide-previews/${previewId}`),
  /** URL absoluta para usar como src de un iframe. No es JSON; el endpoint
   *  devuelve text/html, así que se carga directo en el iframe con cookies. */
  slidePreviewSlideUrl: (previewId: string, index: number): string =>
    `${API_BASE}/slide-previews/${previewId}/slides/${index}`,
  exportSlidePreview: (
    previewId: string,
    format: "pdf" | "pptx",
    pptxMode: "editable" | "visual" = "editable",
  ) =>
    http<ExportPreviewResponse>(`/slide-previews/${previewId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, pptx_mode: pptxMode }),
    }),

  // ─── Auth (Fase 7) ───
  authLogin: (payload: LoginRequest) =>
    http<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  authLogout: () => http<void>("/auth/logout", { method: "POST" }),
  authRefresh: () => http<LoginResponse>("/auth/refresh", { method: "POST" }),
  authMe: () => http<AuthUser>("/auth/me"),
  authRegister: (payload: RegisterRequest) =>
    http<AuthUser>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
