import { getCsrfToken, triggerUnauthorized } from "./authState";
import type {
  AuthUser,
  BusinessProfile,
  BusinessProfileUpdate,
  Bus,
  BusCreate,
  BusUpdate,
  CalculoPreliminarRespuesta,
  CalendarMonth,
  ClienteFacturacion,
  ClienteFacturacionCreate,
  ClienteFacturacionUpdate,
  Conversation,
  ConversationDetail,
  DailyRecord,
  DailyRecordCreate,
  DailyRecordUpdate,
  DashboardCajaChica,
  DashboardProjection,
  DashboardSummary,
  DashboardTrend,
  DashboardInsight,
  DashboardYearOverYear,
  DesdeCalendarioSolicitud,
  DocumentListFilters,
  DocumentMoveResult,
  DocumentUpdate,
  EmisorFacturacion,
  EmisorFacturacionUpdate,
  Expense,
  ExpenseCreate,
  ExpenseListFilters,
  ExpenseListItem,
  ExpenseUpdate,
  ExtraIncome,
  ExtraIncomeCreate,
  ExtraIncomeUpdate,
  ExportPreviewResponse,
  Folder,
  FolderCreate,
  FolderSummary,
  FolderUpdate,
  Invoice,
  InvoiceAttachResult,
  InvoiceListFilters,
  InvoiceMoveResult,
  InvoiceUpdate,
  InvoiceUploadResult,
  LibraryDocument,
  LoginRequest,
  MoveConflict,
  MoveInvoiceToDocumentsInput,
  MoveInvoiceToDocumentsResult,
  Notification,
  NotificationCounts,
  NotificationListFilters,
  UploadDocumentResult,
  UploadOnConflict,
  LoginResponse,
  MonthlyNoteUpsert,
  MonthlyRate,
  MonthlyRateUpsert,
  PayrollWeek,
  PreliminarDetalle,
  PreliminarGenerada,
  PreliminarResumen,
  PreliminarSolicitud,
  RegisterInvoiceAsExpense,
  RegisterInvoiceAsIncome,
  RegisterRequest,
  ShareLink,
  SlidePreviewMeta,
  TarifaChangeRequest,
  TarifaChangeResponse,
  UploadDocumentInput,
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

/** POST con JSON que devuelve un archivo (p. ej. el PDF de una vista previa).
 * Mismo manejo que `http()`: CSRF, 401 y errores como `Error("422 ...: {detail}")`. */
async function httpBlob(path: string, body: unknown): Promise<Blob> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const csrf = getCsrfToken();
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    triggerUnauthorized();
    throw new Error("401 Sin sesión");
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${res.statusText}: ${detail}`);
  }
  return res.blob();
}

/** Texto legible de un error de la API. Los errores de `http()` vienen como
 * `"415 Unsupported Media Type: {"detail":"..."}"`; si el `detail` es un
 * texto, devolvemos solo eso. Si no, el mensaje tal cual. */
export function apiErrorMessage(e: unknown): string {
  const msg = e instanceof Error ? e.message : String(e);
  const start = msg.indexOf("{");
  if (start >= 0) {
    try {
      const detail = JSON.parse(msg.slice(start))?.detail;
      if (typeof detail === "string" && detail.trim()) return detail;
      if (typeof detail?.message === "string") return detail.message;
    } catch {
      /* no era JSON: devolvemos el mensaje original */
    }
  }
  return msg;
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

  // Liquidación semanal del chofer (semana lun–sáb que contiene `fecha`).
  getPayrollWeek: (busId: number, fecha: string) =>
    http<PayrollWeek>(`/payroll/week?bus_id=${busId}&fecha=${fecha}`),

  createRecord: (payload: DailyRecordCreate) =>
    http<DailyRecord>("/records", { method: "POST", body: JSON.stringify(payload) }),
  updateRecord: (id: number, payload: DailyRecordUpdate) =>
    http<DailyRecord>(`/records/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  listExpenses: (f: ExpenseListFilters = {}) => {
    const p = new URLSearchParams();
    if (f.scope) p.set("scope", f.scope);
    if (f.bus_ids && f.bus_ids.length > 0) p.set("bus_ids", f.bus_ids.join(","));
    if (f.categorias && f.categorias.length > 0) {
      // Multi-categoría (drill-down del dashboard). Si está presente, tiene
      // prioridad sobre `categoria` en el backend.
      p.set("categorias", f.categorias.join(","));
    } else if (f.categoria) {
      p.set("categoria", f.categoria);
    }
    if (f.desde) p.set("desde", f.desde);
    if (f.hasta) p.set("hasta", f.hasta);
    if (f.monto_min) p.set("monto_min", f.monto_min);
    if (f.monto_max) p.set("monto_max", f.monto_max);
    if (f.con_factura != null) p.set("con_factura", String(f.con_factura));
    if (f.q) p.set("q", f.q);
    const qs = p.toString();
    return http<ExpenseListItem[]>(`/expenses${qs ? `?${qs}` : ""}`);
  },
  createExpense: (payload: ExpenseCreate) =>
    http<Expense>("/expenses", { method: "POST", body: JSON.stringify(payload) }),
  getExpense: (id: number) => http<Expense>(`/expenses/${id}`),
  updateExpense: (id: number, payload: ExpenseUpdate) =>
    http<Expense>(`/expenses/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteExpense: (id: number) => http<void>(`/expenses/${id}`, { method: "DELETE" }),

  createExtraIncome: (payload: ExtraIncomeCreate) =>
    http<ExtraIncome>("/extra-incomes", { method: "POST", body: JSON.stringify(payload) }),
  getExtraIncome: (id: number) => http<ExtraIncome>(`/extra-incomes/${id}`),
  updateExtraIncome: (id: number, payload: ExtraIncomeUpdate) =>
    http<ExtraIncome>(`/extra-incomes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteExtraIncome: (id: number) =>
    http<void>(`/extra-incomes/${id}`, { method: "DELETE" }),

  upsertMonthlyNote: (payload: MonthlyNoteUpsert) =>
    http<{ id: number; contenido: string }>("/monthly-notes", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getMonthlyRate: (busId: number, year: number, month: number) =>
    http<MonthlyRate | null>(
      `/monthly-rates?bus_id=${busId}&year=${year}&month=${month}`,
    ),
  upsertMonthlyRate: (payload: MonthlyRateUpsert) =>
    http<MonthlyRate>("/monthly-rates", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteMonthlyRate: (busId: number, year: number, month: number) =>
    http<void>(
      `/monthly-rates?bus_id=${busId}&year=${year}&month=${month}`,
      { method: "DELETE" },
    ),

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

  // ─── Insights con IA del dashboard (Fase 12, cache Fase 14.A) ───
  // El backend cachea cada análisis por sus params. Pasar `force=true` para
  // ignorar cache y regenerar (botón "Actualizar" del card). En reloads y
  // cambios de filtros NO pasar force → usa cache.
  getMonthlyInsight: (year: number, month: number, force = false) =>
    http<DashboardInsight>(
      `/dashboard/insights/monthly?year=${year}&month=${month}${force ? "&force=true" : ""}`,
    ),
  getRecommendationsInsight: (desde: string, hasta: string, force = false) =>
    http<DashboardInsight>(
      `/dashboard/insights/recommendations?desde=${desde}&hasta=${hasta}${force ? "&force=true" : ""}`,
    ),
  getForecastInsight: (monthsLookback = 12, force = false) =>
    http<DashboardInsight>(
      `/dashboard/insights/forecast?months_lookback=${monthsLookback}${force ? "&force=true" : ""}`,
    ),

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
  /** URL persistente para descargar el preview como PDF/PPTX. El backend
   *  regenera siempre desde el spec del preview (que vive en BD vía
   *  Message.tool_calls), así que esta URL NUNCA expira mientras la
   *  conversación siga existiendo. */
  slidePreviewDownloadUrl: (previewId: string, format: "pdf" | "pptx"): string =>
    `${API_BASE}/slide-previews/${previewId}/download/${format}`,
  /** (Legacy) POST que devuelve un download_id temporal de 24h. Lo dejamos
   *  por compat pero ahora preferimos `slidePreviewDownloadUrl` que es
   *  persistente y sirve directo. */
  exportSlidePreview: (
    previewId: string,
    format: "pdf" | "pptx",
    pptxMode: "editable" | "visual" = "editable",
  ) =>
    http<ExportPreviewResponse>(`/slide-previews/${previewId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, pptx_mode: pptxMode }),
    }),

  // ─── Compartir presentaciones por link público (Fase 15) ───
  /** Crea (o reutiliza) el link público de una presentación. Idempotente. */
  createShareLink: (previewId: string) =>
    http<ShareLink>(`/share`, {
      method: "POST",
      body: JSON.stringify({
        resource_type: "slide_preview",
        resource_ref: previewId,
      }),
    }),
  /** Deja de compartir: revoca el link (deja de servir al instante). */
  revokeShareLink: (token: string) =>
    http<ShareLink>(`/share/${token}/revoke`, { method: "POST" }),

  // ─── Facturas / OCR (Fase 6) ───
  listInvoices: (f: InvoiceListFilters = {}) => {
    const p = new URLSearchParams();
    if (f.kind) p.set("kind", f.kind);
    if (f.bus_id != null) p.set("bus_id", String(f.bus_id));
    if (f.emisor_ruc) p.set("emisor_ruc", f.emisor_ruc);
    if (f.subida_desde) p.set("subida_desde", f.subida_desde);
    if (f.subida_hasta) p.set("subida_hasta", f.subida_hasta);
    if (f.fecha_desde) p.set("fecha_desde", f.fecha_desde);
    if (f.fecha_hasta) p.set("fecha_hasta", f.fecha_hasta);
    if (f.monto_min) p.set("monto_min", f.monto_min);
    if (f.monto_max) p.set("monto_max", f.monto_max);
    if (f.unlinked != null) p.set("unlinked", String(f.unlinked));
    const qs = p.toString();
    return http<Invoice[]>(`/invoices${qs ? `?${qs}` : ""}`);
  },
  getInvoice: (id: number) => http<Invoice>(`/invoices/${id}`),
  getInvoiceDuplicates: (id: number) =>
    http<Invoice[]>(`/invoices/${id}/duplicates`),
  uploadInvoice: (file: File, force = false): Promise<InvoiceUploadResult> => {
    const fd = new FormData();
    fd.append("file", file);
    return httpForm<InvoiceUploadResult>(
      `/invoices${force ? "?force=true" : ""}`,
      fd
    );
  },
  /** Sube una factura y la vincula a un GASTO existente (sin crear gasto nuevo).
   * `force` sube aunque el archivo ya exista; `replace` reemplaza la vinculada. */
  attachInvoiceToExpense: (
    expenseId: number,
    file: File,
    opts: { force?: boolean; replace?: boolean } = {}
  ): Promise<InvoiceAttachResult> => {
    const fd = new FormData();
    fd.append("file", file);
    const q = new URLSearchParams();
    if (opts.force) q.set("force", "true");
    if (opts.replace) q.set("replace", "true");
    const qs = q.toString();
    return httpForm<InvoiceAttachResult>(
      `/invoices/attach-to-expense/${expenseId}${qs ? `?${qs}` : ""}`,
      fd
    );
  },
  /** Sube una factura y la vincula a un INGRESO extra existente. */
  attachInvoiceToIncome: (
    incomeId: number,
    file: File,
    opts: { force?: boolean; replace?: boolean } = {}
  ): Promise<InvoiceAttachResult> => {
    const fd = new FormData();
    fd.append("file", file);
    const q = new URLSearchParams();
    if (opts.force) q.set("force", "true");
    if (opts.replace) q.set("replace", "true");
    const qs = q.toString();
    return httpForm<InvoiceAttachResult>(
      `/invoices/attach-to-income/${incomeId}${qs ? `?${qs}` : ""}`,
      fd
    );
  },
  /** Vincula una factura ya existente (sin movimiento) a un gasto existente.
   * `replace=true` borra la factura ya vinculada al gasto (si la hay) antes
   * de vincular esta. */
  linkInvoiceToExpense: (
    invoiceId: number,
    expenseId: number,
    opts: { replace?: boolean } = {}
  ) => {
    const qs = opts.replace ? "?replace=true" : "";
    return http<Invoice>(
      `/invoices/${invoiceId}/link-to-expense/${expenseId}${qs}`,
      { method: "POST" }
    );
  },
  linkInvoiceToIncome: (
    invoiceId: number,
    incomeId: number,
    opts: { replace?: boolean } = {}
  ) => {
    const qs = opts.replace ? "?replace=true" : "";
    return http<Invoice>(
      `/invoices/${invoiceId}/link-to-income/${incomeId}${qs}`,
      { method: "POST" }
    );
  },
  /** Factura vinculada a un gasto/ingreso (o null). */
  getInvoiceForMovement: (params: { expenseId?: number; incomeId?: number }) => {
    const p = new URLSearchParams();
    if (params.expenseId != null) p.set("expense_id", String(params.expenseId));
    if (params.incomeId != null) p.set("extra_income_id", String(params.incomeId));
    return http<Invoice | null>(`/invoices/for-movement?${p.toString()}`);
  },
  updateInvoice: (id: number, payload: InvoiceUpdate) =>
    http<Invoice>(`/invoices/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  registerInvoiceAsExpense: (id: number, payload: RegisterInvoiceAsExpense) =>
    http<Invoice>(`/invoices/${id}/register-as-expense`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  registerInvoiceAsIncome: (id: number, payload: RegisterInvoiceAsIncome) =>
    http<Invoice>(`/invoices/${id}/register-as-income`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteInvoice: (id: number, deleteLinked = false) =>
    http<void>(`/invoices/${id}${deleteLinked ? "?delete_linked=true" : ""}`, {
      method: "DELETE",
    }),
  /** URL absoluta del archivo original (img src / iframe). Sirve con cookies. */
  invoiceFileUrl: (id: number) => `${API_BASE}/invoices/${id}/file`,
  /** Mueve un documento de la biblioteca a Facturas: el backend copia el
   * archivo, lee el comprobante (OCR, ~5–15 s) y borra el documento. Si el
   * archivo ya estaba en Facturas, `invoice` viene null + `duplicate_of` y el
   * documento NO se borra (`force=true` lo mueve igual). */
  /** `removeSource`: si ya está en Facturas, quita el documento y guarda su
   *  vencimiento/carpeta/buses en esa factura (para restaurarlos al volver). */
  moveDocumentToInvoices: (id: number, force = false, removeSource = false) =>
    http<InvoiceMoveResult>(
      `/invoices/from-document/${id}?force=${force}&remove_source=${removeSource}`,
      { method: "POST" },
    ),
  /**
   * Mueve una factura a Documentos (el backend copia el archivo y borra la
   * factura). Si la factura está registrada como gasto/ingreso y no se pasa
   * `linked`, o si el archivo ya está en Documentos, el backend responde 409:
   * devolvemos `{ kind: "conflict", conflict }` para que el caller pregunte y
   * reintente (igual que `uploadDocument`).
   */
  moveInvoiceToDocuments: async (
    id: number,
    body: MoveInvoiceToDocumentsInput = {},
  ): Promise<MoveInvoiceToDocumentsResult> => {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    const res = await fetch(`${API_BASE}/library/documents/from-invoice/${id}`, {
      method: "POST",
      credentials: "include",
      headers,
      body: JSON.stringify(body),
    });
    if (res.status === 401) {
      triggerUnauthorized();
      throw new Error("401 Sin sesión");
    }
    if (res.status === 409) {
      const payload = await res.json().catch(() => null);
      const conflict = (payload?.detail ?? payload) as MoveConflict | null;
      if (
        conflict &&
        (conflict.error === "linked_movement" || conflict.error === "duplicate")
      ) {
        return { kind: "conflict", conflict };
      }
      // 409 con otra forma: tratamos como error normal.
      throw new Error(`409 ${JSON.stringify(payload)}`);
    }
    if (!res.ok) {
      const detail = await res.text().catch(() => res.statusText);
      throw new Error(`${res.status} ${res.statusText}: ${detail}`);
    }
    const result = (await res.json()) as DocumentMoveResult;
    return { kind: "ok", result };
  },

  // ─── Módulo Documentos / biblioteca (Fase 10.1 + 10.2) ───
  /**
   * Lista carpetas del usuario. Sin filtros = todas las carpetas (plano).
   * `parentFolderId` filtra hijos directos de una carpeta;
   * `parentFolderId = null` + `inRoot = true` filtra solo carpetas raíz.
   */
  listFolders: (opts: { parentFolderId?: number | null; inRoot?: boolean } = {}) => {
    const p = new URLSearchParams();
    if (opts.parentFolderId != null) {
      p.set("parent_folder_id", String(opts.parentFolderId));
    }
    if (opts.inRoot) p.set("in_root", "true");
    const qs = p.toString();
    return http<Folder[]>(`/library/folders${qs ? `?${qs}` : ""}`);
  },
  createFolder: (payload: FolderCreate) =>
    http<Folder>("/library/folders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateFolder: (id: number, payload: FolderUpdate) =>
    http<Folder>(`/library/folders/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  /** Resumen del contenido de una carpeta (counts directos + recursivos).
   * Útil para el diálogo de confirmación antes de borrar. */
  getFolderSummary: (id: number) =>
    http<FolderSummary>(`/library/folders/${id}/summary`),
  /** Borra una carpeta. `cascade=true` elimina hijos (carpetas y documentos);
   * sin cascade el backend responde 409 si la carpeta no está vacía. */
  deleteFolder: (id: number, cascade = false) =>
    http<void>(
      `/library/folders/${id}${cascade ? "?cascade=true" : ""}`,
      { method: "DELETE" }
    ),

  listDocuments: (f: DocumentListFilters = {}) => {
    const p = new URLSearchParams();
    if (f.folder_id != null) p.set("folder_id", String(f.folder_id));
    if (f.in_root) p.set("in_root", "true");
    if (f.q) p.set("q", f.q);
    if (f.extension) p.set("extension", f.extension);
    if (f.bus_ids && f.bus_ids.length > 0) p.set("bus_ids", f.bus_ids.join(","));
    if (f.scope) p.set("scope", f.scope);
    if (f.vence_antes) p.set("vence_antes", f.vence_antes);
    if (f.vence_despues) p.set("vence_despues", f.vence_despues);
    if (f.vencidos) p.set("vencidos", "true");
    const qs = p.toString();
    return http<LibraryDocument[]>(`/library/documents${qs ? `?${qs}` : ""}`);
  },
  getDocument: (id: number) =>
    http<LibraryDocument>(`/library/documents/${id}`),
  /**
   * Sube un documento. El backend extrae texto sin bloquear (lo cachea en BD
   * para que Sia lo lea en Fase 10.3).
   *
   * Si el nombre ya existe en la misma carpeta y NO se pasa `onConflict`,
   * el backend devuelve 409 con info del existente y un `suggested_name`.
   * Devolvemos `{ kind: "conflict", conflict }` para que el caller muestre el
   * diálogo de "reemplazar / mantener ambos / cancelar". Cuando reintenta con
   * `onConflict: "replace"` o `"auto_rename"` el backend resuelve y la
   * respuesta vuelve como `{ kind: "ok", document }`.
   */
  uploadDocument: async (
    file: File,
    input: UploadDocumentInput,
    onConflict?: UploadOnConflict,
  ): Promise<UploadDocumentResult> => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", input.name);
    if (input.description != null) fd.append("description", input.description);
    if (input.folder_id != null) fd.append("folder_id", String(input.folder_id));
    if (input.fecha_vencimiento) {
      fd.append("fecha_vencimiento", input.fecha_vencimiento);
    }
    fd.append("scope", input.scope);
    if (input.bus_id != null) fd.append("bus_id", String(input.bus_id));
    if (input.bus_ids && input.bus_ids.length > 0) {
      fd.append("bus_ids", input.bus_ids.join(","));
    }
    const qs = onConflict ? `?on_conflict=${onConflict}` : "";
    const headers: Record<string, string> = {};
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    const res = await fetch(`${API_BASE}/library/documents${qs}`, {
      method: "POST",
      credentials: "include",
      headers,
      body: fd,
    });
    if (res.status === 401) {
      triggerUnauthorized();
      throw new Error("401 Sin sesión");
    }
    if (res.status === 409) {
      // Conflict: el backend mandó detail con UploadNameConflict.
      const body = await res.json().catch(() => null);
      const conflict = body?.detail ?? body;
      if (conflict && conflict.error === "name_conflict") {
        return { kind: "conflict", conflict };
      }
      // 409 con otra forma: tratamos como error normal.
      throw new Error(`409 ${JSON.stringify(body)}`);
    }
    if (!res.ok) {
      const detail = await res.text().catch(() => res.statusText);
      throw new Error(`${res.status} ${res.statusText}: ${detail}`);
    }
    const document = (await res.json()) as LibraryDocument;
    return { kind: "ok", document };
  },
  updateDocument: (id: number, payload: DocumentUpdate) =>
    http<LibraryDocument>(`/library/documents/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteDocument: (id: number) =>
    http<void>(`/library/documents/${id}`, { method: "DELETE" }),
  /** URL absoluta del archivo original. Sirve con cookies — usar como `src`
   * de un iframe (PDFs) o `img` (imágenes). El backend setea
   * `Content-Disposition: inline` para que el browser muestre, no descargue. */
  documentFileUrl: (id: number) => `${API_BASE}/library/documents/${id}/file`,
  /** Texto extraído del documento al subirlo (cache en BD). Pensado para
   * previews de XML/TXT que el browser no puede mostrar. Para DOCX/XLSX/PPTX
   * usamos `documentPreviewPdfUrl` (LibreOffice → PDF, más fiel). */
  documentText: (id: number) =>
    http<{ text: string | null; extension: string }>(
      `/library/documents/${id}/text`
    ),
  /** URL del PDF generado con LibreOffice para preview de Office docs
   * (DOCX, XLSX, PPTX, etc.). El backend cachea el PDF — primera apertura
   * tarda ~2-3s, después es instantáneo. Si la extensión no es convertible
   * devuelve 415; si la conversión falla devuelve 502. */
  documentPreviewPdfUrl: (id: number) =>
    `${API_BASE}/library/documents/${id}/preview.pdf`,

  // ─── Notificaciones (Fase 10.4) ───
  listNotifications: (f: NotificationListFilters = {}) => {
    const p = new URLSearchParams();
    if (f.unread_only) p.set("unread_only", "true");
    if (f.include_dismissed) p.set("include_dismissed", "true");
    if (f.kind) p.set("kind", f.kind);
    if (f.limit != null) p.set("limit", String(f.limit));
    const qs = p.toString();
    return http<Notification[]>(`/notifications${qs ? `?${qs}` : ""}`);
  },
  getNotificationCounts: () =>
    http<NotificationCounts>("/notifications/counts"),
  markNotificationSeen: (id: number) =>
    http<Notification>(`/notifications/${id}/seen`, { method: "POST" }),
  markAllNotificationsSeen: () =>
    http<void>("/notifications/mark-all-seen", { method: "POST" }),
  dismissNotification: (id: number) =>
    http<void>(`/notifications/${id}`, { method: "DELETE" }),
  /** Fuerza una reconciliación inmediata (útil tras editar un doc). */
  reconcileNotifications: () =>
    http<{ ok: boolean; created: number; updated: number; deleted: number }>(
      "/notifications/reconcile",
      { method: "POST" }
    ),

  // ─── Facturación: preliminares de factura ───
  // Los montos (IGV, total, detracción, neto, cuotas, letras) los calcula el
  // backend; la web solo muestra lo que devuelven estas rutas.
  getEmisorFacturacion: () => http<EmisorFacturacion>("/preliminares/emisor"),
  updateEmisorFacturacion: (payload: EmisorFacturacionUpdate) =>
    http<EmisorFacturacion>("/preliminares/emisor", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  listClientesFacturacion: () => http<ClienteFacturacion[]>("/preliminares/clientes"),
  createClienteFacturacion: (payload: ClienteFacturacionCreate) =>
    http<ClienteFacturacion>("/preliminares/clientes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateClienteFacturacion: (id: number, payload: ClienteFacturacionUpdate) =>
    http<ClienteFacturacion>(`/preliminares/clientes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteClienteFacturacion: (id: number) =>
    http<void>(`/preliminares/clientes/${id}`, { method: "DELETE" }),
  /** Cálculo con ítems escritos a mano, sin guardar ni consumir número. */
  calcularPreliminar: (payload: PreliminarSolicitud) =>
    http<CalculoPreliminarRespuesta>("/preliminares/calcular", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Cálculo desde el calendario (`solo_calculo`), sin guardar ni consumir número. */
  calcularDesdeCalendario: (payload: DesdeCalendarioSolicitud) =>
    http<CalculoPreliminarRespuesta>("/preliminares/desde-calendario", {
      method: "POST",
      body: JSON.stringify({ ...payload, solo_calculo: true }),
    }),
  /** Genera la preliminar con ítems a mano: consume el siguiente número. */
  generarPreliminar: (payload: PreliminarSolicitud) =>
    http<PreliminarGenerada>("/preliminares", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Genera la preliminar desde el calendario: consume el siguiente número. */
  generarDesdeCalendario: (payload: DesdeCalendarioSolicitud) =>
    http<PreliminarGenerada>("/preliminares/desde-calendario", {
      method: "POST",
      body: JSON.stringify({ ...payload, solo_calculo: false }),
    }),
  /** PDF de la vista previa (ítems a mano), sin guardar ni consumir número. */
  vistaPreviaPreliminar: (payload: PreliminarSolicitud) =>
    httpBlob("/preliminares/vista-previa", payload),
  /** PDF de la vista previa desde el calendario, sin guardar ni consumir número. */
  vistaPreviaDesdeCalendario: (payload: DesdeCalendarioSolicitud) =>
    httpBlob("/preliminares/desde-calendario/vista-previa", payload),
  listPreliminares: (limite = 50, desplazamiento = 0) =>
    http<PreliminarResumen[]>(
      `/preliminares?limite=${limite}&desplazamiento=${desplazamiento}`,
    ),
  getPreliminar: (id: number) => http<PreliminarDetalle>(`/preliminares/${id}`),
  /** PDF redibujado desde el historial. `inline` para verlo en el navegador;
   *  sin él, el navegador lo descarga. Sirve con cookies. */
  preliminarPdfUrl: (id: number, inline = false) =>
    `${API_BASE}/preliminares/${id}/pdf${inline ? "?inline=true" : ""}`,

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
