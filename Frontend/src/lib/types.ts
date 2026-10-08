export type ExpenseCategory =
  | "llantas"
  | "combustible"
  | "sueldo"
  | "adelanto_sueldo"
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
  /** Hex color #RRGGBB para identificación visual (calendar, dashboard,
   *  etc). Auto-asignado por el backend según orden de creación si el
   *  user no lo eligió. Puede ser null en buses creados antes de la
   *  migration `c3d5e7f9a2b4_add_bus_color`. */
  color: string | null;
  /** Sueldo del chofer de este bus (liquidación semanal). null = el
   *  cálculo usa el default (90 diario / 15 por viaje). */
  sueldo_diario: string | null;
  monto_por_viaje: string | null;
}

export interface BusCreate {
  placa: string;
  alias: string;
  modelo?: string | null;
  color?: string | null;
  sueldo_diario?: string | null;
  monto_por_viaje?: string | null;
}

export interface BusUpdate {
  placa?: string;
  alias?: string;
  modelo?: string | null;
  color?: string | null;
  sueldo_diario?: string | null;
  monto_por_viaje?: string | null;
}

export interface PayrollAdvance {
  id: number;
  fecha: string;
  descripcion: string;
  monto: string;
}

export interface PayrollWeek {
  bus_id: number;
  bus_alias: string;
  semana_inicio: string; // lunes (ISO)
  semana_fin: string; // sábado (ISO)
  sueldo_diario: string;
  monto_por_viaje: string;
  usa_default: boolean;
  dias_trabajados: number;
  viajes_internos: number;
  monto_dias: string;
  monto_viajes: string;
  bruto: string;
  adelantos: PayrollAdvance[];
  total_adelantos: string;
  a_pagar: string;
}

export interface Expense {
  id: number;
  bus_id: number | null;
  fecha: string;
  descripcion: string;
  monto: string;
  categoria: ExpenseCategory;
  created_by: string;
  /** Alcance del gasto (un bus / compartido / extracurricular). */
  scope?: ExpenseScope;
  /** En el calendario de un bus: monto original de la factura repartida. */
  monto_total_compartido?: string | null;
  /** Reparto por bus (solo en gastos compartidos, vía getExpense). */
  buses?: ExpenseBusShare[];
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

/** Día de otro mes que completa la semana lun–dom del grid. Traslúcido y
 *  editable (al clickearlo la UI navega a su mes). */
export interface CalendarOverflowDay {
  fecha: string;
  trabajado: boolean | null;
  tarifa_valor: string | null;
  record_id: number | null;
  expenses_count: number;
  extras_count: number;
  has_fuel: boolean;
  has_salary: boolean;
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
  overflow_days: CalendarOverflowDay[];
  expenses: Expense[];
  expenses_by_category: CalendarExpenseGroup[];
  extra_incomes: ExtraIncome[];
  totals: CalendarTotals;
  monthly_note: string | null;
  /** Tarifa oficial del mes fijada por el user desde el banner del
   *  calendario. Si es null, aún no la fijó (o fue borrada) y el N7 del
   *  Excel usa el fallback (tarifa vigente al fin del mes). */
  monthly_rate: string | null;
}

export interface MonthlyNoteUpsert {
  bus_id: number;
  year: number;
  month: number;
  contenido: string;
}

export interface MonthlyRate {
  id: number;
  bus_id: number;
  year: number;
  month: number;
  valor: string;
}

export interface MonthlyRateUpsert {
  bus_id: number;
  year: number;
  month: number;
  valor: string;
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
  /** Si true (default), las tarifas de UN solo día creadas por el user
   *  desde el DayDetail se preservan al aplicar el cambio del rango. */
  preserve_day_overrides?: boolean;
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

// === Dashboard Insights (Fase 12) ===

export type InsightKind =
  | "monthly_analysis"
  | "recommendations"
  | "forecast";

export interface DashboardInsight {
  kind: InsightKind;
  period_desde: string | null;
  period_hasta: string | null;
  /** Markdown del LLM. Si la llamada falla viene vacío — tratarlo como error
   * suave en el frontend. */
  markdown: string;
  /** Datos crudos usados para generar el insight (debug + posible re-render). */
  snapshot: Record<string, unknown>;
  /** Fase 14.A — timestamp ISO de cuándo se generó/cacheó. Null si la
   * llamada falló y no se cacheó nada. */
  generated_at: string | null;
  /** Fase 14.A — true si vino del cache (no disparó al LLM en este request). */
  cached: boolean;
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
  attachments?: Array<{ file_id: string; kind?: string }>;
};

// === Slide previews (modo Slides del chat) ===

export interface SlidePreviewMetaItem {
  index: number;
  template: string;
}

export interface SlidePreviewMeta {
  preview_id: string;
  slides_count: number;
  base_name: string;
  expires_at: number;
  slides: SlidePreviewMetaItem[];
}

export interface ExportPreviewResponse {
  download_id: string;
  format: string;
  filename: string;
  size_bytes: number;
}

/** Link público de solo-lectura para compartir una presentación (Fase 15).
 *  `share_path` es relativo (`/api/share/<token>`); el front lo vuelve absoluto
 *  anteponiendo `window.location.origin`. */
export interface ShareLink {
  token: string;
  resource_type: string;
  resource_ref: string;
  share_path: string;
  created_at: string;
  revoked: boolean;
}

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

export interface ExpenseUpdate {
  bus_id?: number | null;
  fecha?: string;
  descripcion?: string;
  monto?: string;
  categoria?: ExpenseCategory;
  /** Cambiar el alcance del gasto. */
  scope?: ExpenseScope;
  /** Reparto por bus al editar un gasto compartido (suma == monto). */
  buses?: { bus_id: number; monto_parte: string }[];
}

export interface ExtraIncomeUpdate {
  bus_id?: number;
  fecha?: string;
  descripcion?: string;
  monto?: string;
}

// ─── Módulo Gastos (Fase 9.2) ───

export type ExpenseScope =
  | "un_bus"
  | "varios_buses"
  | "todos_los_buses"
  | "extracurricular";

export interface ExpenseBusShare {
  bus_id: number;
  alias: string | null;
  monto_parte: string;
}

export interface ExpenseListItem {
  id: number;
  fecha: string;
  descripcion: string;
  monto: string;
  categoria: ExpenseCategory;
  scope: ExpenseScope;
  created_by: string;
  bus_id: number | null;
  bus_alias: string | null;
  buses: ExpenseBusShare[];
  invoice_id: number | null;
}

export interface ExpenseListFilters {
  scope?: ExpenseScope | null;
  bus_ids?: number[] | null;
  /** Single-category filter (legacy, módulo Gastos). */
  categoria?: ExpenseCategory | null;
  /** Multi-categoría — para el drill-down del dashboard (Fase 11).
   * Si está presente, tiene prioridad sobre `categoria`. */
  categorias?: ExpenseCategory[] | null;
  desde?: string | null;
  hasta?: string | null;
  monto_min?: string | null;
  monto_max?: string | null;
  con_factura?: boolean | null;
  q?: string | null;
}

// ─── BusinessProfile (datos del usuario/empresa) ───

export type RegimenTributario = "NRUS" | "RER" | "MYPE" | "General" | "Otro";

export interface BusinessProfile {
  razon_social: string | null;
  ruc: string | null;
  giro_negocio: string | null;
  regimen_tributario: RegimenTributario | null;
  direccion: string | null;
  ciudad: string | null;
  provincia: string | null;
  telefono: string | null;
  email: string | null;
  rep_primer_nombre: string | null;
  rep_segundo_nombre: string | null;
  rep_tercer_nombre: string | null;
  rep_apellido_paterno: string | null;
  rep_apellido_materno: string | null;
  rep_dni: string | null;
  rep_cargo: string | null;
  cuenta_bancaria: string | null;
  cci: string | null;
  has_logo: boolean;
  has_letterhead: boolean;
  letterhead_mime: string | null;
  nombre_completo_representante: string | null;
}

export type BusinessProfileUpdate = Partial<
  Omit<
    BusinessProfile,
    "has_logo" | "has_letterhead" | "letterhead_mime" | "nombre_completo_representante"
  >
>;

// ─── Uploads de archivos adjuntados al chat (PDF/DOCX/PPTX/XLSX/XML) ───

export type AttachmentFileType = "pdf" | "docx" | "pptx" | "xlsx" | "xml" | "image";

export interface UploadInfo {
  file_id: string;
  original_name: string;
  size_bytes: number;
  pages: number;
  created_at: number;
  expires_at: number;
  file_type: AttachmentFileType;
}

// ─── Facturas / OCR (Fase 6) ───

export type InvoiceKind = "gasto" | "ingreso" | "indeterminado";
export type InvoiceFileKind = "image" | "pdf" | "xml";

export interface Invoice {
  id: number;
  file_kind: InvoiceFileKind;
  file_mime: string;
  file_size_bytes: number;
  original_filename: string;
  kind: InvoiceKind;
  emisor_razon_social: string | null;
  emisor_ruc: string | null;
  serie: string | null;
  numero: string | null;
  fecha_factura: string | null;
  fecha_subida: string;
  monto_total: string | null;
  moneda: string;
  descripcion: string | null;
  confidence_score: number | null;
  bus_id: number | null;
  expense_id: number | null;
  extra_income_id: number | null;
  notes: string | null;
  /** false = borrador (recién subida, no aparece en el listado);
   *  true = archivada (guardada o con gasto/ingreso registrado). */
  guardada: boolean;
  created_at: string;
  updated_at: string;
  /** Fecha del gasto/ingreso vinculado (la del calendario). Solo se popula en
   * vistas que la necesitan (ej. listado de posibles duplicados). */
  linked_movement_fecha?: string | null;
}

export interface InvoiceExtractedItem {
  descripcion?: string | null;
  cantidad?: string | null;
  monto?: number | null;
}

/** Respuesta del POST /api/invoices (upload + OCR).
 *
 * `invoice` viene en null si se detectó un duplicado EXACTO (mismo archivo) y
 * no se forzó: en ese caso `duplicate_of` trae la factura existente.
 * `possible_duplicates` son coincidencias por RUC+serie+número (aviso blando).
 */
export interface InvoiceUploadResult {
  invoice: Invoice | null;
  extracted: Record<string, unknown> & {
    items?: InvoiceExtractedItem[];
    sugerencia_categoria?: string | null;
    notas_ocr?: string | null;
  };
  needs_date: boolean;
  needs_bus: boolean;
  sugerencia_categoria: string | null;
  notas_ocr: string | null;
  warning: string | null;
  duplicate_of: Invoice | null;
  possible_duplicates: Invoice[];
}

/** Respuesta de adjuntar una factura a un gasto/ingreso existente (calendario
 * y módulo Gastos). Si el archivo ya existe y no se forzó, `invoice` viene null
 * y `duplicate_of` trae la existente para avisar. */
export interface InvoiceAttachResult {
  invoice: Invoice | null;
  duplicate_of: Invoice | null;
}

/** Respuesta de mover un documento a Facturas
 * (`POST /api/invoices/from-document/{id}`). Igual que el upload + el id del
 * documento de origen. Si el archivo ya estaba en Facturas, `invoice` viene
 * null, `duplicate_of` trae la existente y el documento NO se borró. */
export interface InvoiceMoveResult extends InvoiceUploadResult {
  source_document_id: number;
}

export interface InvoiceUpdate {
  kind?: InvoiceKind;
  emisor_razon_social?: string | null;
  emisor_ruc?: string | null;
  serie?: string | null;
  numero?: string | null;
  fecha_factura?: string | null;
  monto_total?: string | null;
  moneda?: string | null;
  descripcion?: string | null;
  bus_id?: number | null;
  notes?: string | null;
  guardada?: boolean;
}

export interface RegisterInvoiceAsExpense {
  bus_id?: number | null;
  fecha?: string | null;
  descripcion?: string | null;
  monto?: string | null;
  categoria?: ExpenseCategory | null;
  scope?: ExpenseScope | null;
  buses?: { bus_id: number; monto_parte: string }[] | null;
}

export interface RegisterInvoiceAsIncome {
  bus_id: number;
  fecha?: string | null;
  descripcion?: string | null;
  monto?: string | null;
}

export interface InvoiceListFilters {
  kind?: InvoiceKind | null;
  bus_id?: number | null;
  emisor_ruc?: string | null;
  subida_desde?: string | null;
  subida_hasta?: string | null;
  fecha_desde?: string | null;
  fecha_hasta?: string | null;
  monto_min?: string | null;
  monto_max?: string | null;
  /** true = solo facturas sin vincular a un gasto/ingreso. */
  unlinked?: boolean | null;
}

// ─── Módulo Documentos / biblioteca (Fase 10.1 + 10.2) ───
//
// La API vive en `/api/library/*` para no colisionar con `/api/documents/*`,
// que es el endpoint legacy de documentos generados por Sia (Fase 5). En la UI
// le seguimos diciendo "Documentos".

/** Alcance de un documento, análogo a `ExpenseScope`. */
export type DocumentScope =
  | "un_bus"
  | "varios_buses"
  | "todos_los_buses"
  | "general";

/** Carpeta del árbol de la biblioteca. `parent_folder_id` null = carpeta raíz. */
export interface Folder {
  id: number;
  name: string;
  parent_folder_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface FolderCreate {
  name: string;
  parent_folder_id?: number | null;
}

export interface FolderUpdate {
  name?: string;
  parent_folder_id?: number | null;
}

/** Bus asociado a un documento compartido (a diferencia de gastos, no hay
 * `monto_parte` — los documentos no se "reparten"). */
export interface DocumentBusShare {
  bus_id: number;
  alias: string | null;
}

/**
 * Documento de la biblioteca. Se llama `LibraryDocument` (y no `Document`)
 * para no colisionar con el tipo global del DOM `Document`.
 */
export interface LibraryDocument {
  id: number;
  name: string;
  description: string | null;
  fecha_subida: string;
  fecha_vencimiento: string | null;

  folder_id: number | null;

  file_mime: string;
  file_extension: string;
  file_size_bytes: number;
  original_filename: string;

  scope: DocumentScope;
  bus_id: number | null;
  /** Para `un_bus` trae 1 entry, para `varios_buses` / `todos_los_buses` trae N,
   * para `general` queda vacío. */
  buses: DocumentBusShare[];

  created_at: string;
  updated_at: string;
}

/** Payload para `POST /api/library/documents` (multipart). El archivo se manda
 * por separado al método `uploadDocument`. */
export interface UploadDocumentInput {
  name: string;
  description?: string | null;
  folder_id?: number | null;
  fecha_vencimiento?: string | null;
  scope: DocumentScope;
  /** Solo para `scope = "un_bus"`. */
  bus_id?: number | null;
  /** Solo para `scope = "varios_buses"`. Para `todos_los_buses` el backend
   * arma la lista solo. */
  bus_ids?: number[] | null;
}

export interface DocumentUpdate {
  name?: string;
  description?: string | null;
  fecha_vencimiento?: string | null;
  folder_id?: number | null;
  scope?: DocumentScope;
  bus_id?: number | null;
  bus_ids?: number[] | null;
}

/** Cuando subes un documento con un nombre que ya existe en la misma carpeta,
 * el backend devuelve 409 con esta info para que el frontend te pregunte qué
 * hacer (igual que Windows/Drive). */
export interface UploadNameConflict {
  error: "name_conflict";
  message: string;
  existing_id: number;
  existing_name: string;
  existing_original_filename: string;
  existing_fecha_subida: string;
  /** Nombre alternativo libre, ej. "SOAT (1)". */
  suggested_name: string;
}

/** Estrategia para resolver un conflicto de nombre al subir un documento.
 *   - undefined : sin estrategia; si hay conflicto el backend devuelve 409.
 *   - "auto_rename" : usar `suggested_name` (mantener ambos).
 *   - "replace" : sobrescribir el documento existente in-place. */
export type UploadOnConflict = "auto_rename" | "replace";

/** Resultado del upload. Si todo OK → kind: "ok". Si hubo conflicto y no se
 * pasó `onConflict` → kind: "conflict" con la info para que el frontend
 * decida. */
export type UploadDocumentResult =
  | { kind: "ok"; document: LibraryDocument }
  | { kind: "conflict"; conflict: UploadNameConflict };

/** Respuesta de mover una factura a Documentos
 * (`POST /api/library/documents/from-invoice/{id}`). */
export interface DocumentMoveResult {
  document: LibraryDocument;
  source_invoice_id: number;
}

/** 409 al mover una factura a Documentos:
 *   - `linked_movement`: está registrada como gasto/ingreso; hay que elegir
 *     si ese movimiento se mantiene (`keep`) o se borra (`delete`).
 *   - `duplicate`: el mismo archivo ya está en Documentos. */
export interface MoveConflict {
  error: "linked_movement" | "duplicate";
  message: string;
  movement_kind?: "gasto" | "ingreso";
  expense_id?: number | null;
  extra_income_id?: number | null;
  /** YYYY-MM-DD del gasto/ingreso vinculado. */
  fecha?: string | null;
  /** Monto del gasto/ingreso vinculado ("150.00"). */
  monto?: string | null;
  existing_document_id?: number;
  existing_name?: string;
}

/** Body opcional de `moveInvoiceToDocuments`. */
export interface MoveInvoiceToDocumentsInput {
  name?: string;
  folder_id?: number | null;
  linked?: "keep" | "delete";
  force?: boolean;
}

export type MoveInvoiceToDocumentsResult =
  | { kind: "ok"; result: DocumentMoveResult }
  | { kind: "conflict"; conflict: MoveConflict };

/** Resumen del contenido de una carpeta — usado por el diálogo de
 * confirmación antes de borrar (advertimos cuánto se va a borrar). */
export interface FolderSummary {
  folder_id: number;
  name: string;
  /** Hijas directas (no recursivo). */
  direct_subfolders: number;
  /** Documentos directos en esta carpeta. */
  direct_documents: number;
  /** Subcarpetas TOTALES en todo el subárbol. */
  total_subfolders: number;
  /** Documentos TOTALES en todo el subárbol (esta carpeta + descendientes). */
  total_documents: number;
}

export interface DocumentListFilters {
  /** Si se pasa, filtra documentos en esta carpeta. */
  folder_id?: number | null;
  /** Si true, devuelve solo documentos sin carpeta (raíz). */
  in_root?: boolean | null;
  /** Búsqueda libre en `name` y `description`. */
  q?: string | null;
  /** Filtro por extensión (sin punto, ej. "pdf"). */
  extension?: string | null;
  /** Cualquier documento que toque alguno de estos buses. */
  bus_ids?: number[] | null;
  scope?: DocumentScope | null;
  /** Vence antes de esta fecha (ISO yyyy-mm-dd). */
  vence_antes?: string | null;
  /** Vence después de esta fecha. */
  vence_despues?: string | null;
  /** Si true, solo documentos ya vencidos (fecha_vencimiento < hoy). */
  vencidos?: boolean | null;
}

// ─── Notificaciones (Fase 10.4) ───

export type NotificationKind = "document_expiring_soon" | "document_expired";
export type NotificationSeverity = "info" | "warn" | "error";

export interface Notification {
  id: number;
  kind: NotificationKind;
  severity: NotificationSeverity;
  title: string;
  body: string | null;
  /** Si la notif está relacionada a un documento de la biblioteca. */
  related_document_id: number | null;
  /** Nombre del documento relacionado, populated por el backend para
   * conveniencia del frontend (no es columna real). */
  related_document_name: string | null;
  seen_at: string | null;
  dismissed_at: string | null;
  triggered_at: string;
  created_at: string;
  updated_at: string;
}

export interface NotificationCounts {
  /** Total de notificaciones VIVAS (no descartadas). */
  total: number;
  /** No leídas: seen_at IS NULL AND dismissed_at IS NULL. */
  unread: number;
}

export interface NotificationListFilters {
  unread_only?: boolean;
  include_dismissed?: boolean;
  kind?: NotificationKind | null;
  limit?: number;
}

// ─── Auth (Fase 7) ───

export interface AuthUser {
  id: string; // UUID
  email: string | null;
  display_name: string;
  is_superadmin: boolean;
  last_login_at: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
  remember_me: boolean;
}

export interface LoginResponse {
  user: AuthUser;
  csrf_token: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  display_name: string;
  is_superadmin: boolean;
}

// ─── Facturación: preliminares de factura (`/api/preliminares`) ───
//
// Los montos llegan como texto decimal ("16380.00"): los calcula siempre el
// backend (IGV, total, detracción, neto, cuotas y letras). La web solo los
// muestra; nunca hace cuentas con ellos.

export type ModoDetraccion = "auto" | "si" | "no";
export type FormatoPreliminar = "preliminar_sunat" | "factura_sunat";
export type FormaPago = "credito" | "contado";
export type TipoServicio = "principales" | "internos";
export type OrigenPreliminar = "manual" | "calendario" | "sia";

/** Datos del emisor. `razon_social`, `ruc`, `direccion`, `provincia` y
 *  `distrito` son los del perfil del negocio ("Mi empresa"). `faltantes` lista
 *  lo obligatorio que aún no está (razón social, RUC y dirección). */
export interface EmisorFacturacion {
  razon_social: string | null;
  ruc: string | null;
  direccion: string | null;
  urbanizacion: string | null;
  distrito: string | null;
  provincia: string | null;
  departamento: string | null;
  establecimiento: string | null;
  cuenta_detracciones: string | null;
  faltantes: string[];
}

/** Parche parcial: solo cambian los campos enviados (null borra el valor). */
export type EmisorFacturacionUpdate = Partial<Omit<EmisorFacturacion, "faltantes">>;

export interface ClienteFacturacion {
  id: number;
  ruc: string;
  razon_social: string;
  direccion: string;
  /** null = la cuota vence el mismo día del mes siguiente. */
  dias_credito: number | null;
  /** Plazo de los viajes internos; null = el mismo `dias_credito`. */
  dias_credito_internos: number | null;
  detraccion: ModoDetraccion;
  created_at: string;
  updated_at: string;
}

export interface ClienteFacturacionCreate {
  ruc: string;
  razon_social: string;
  direccion: string;
  dias_credito?: number | null;
  dias_credito_internos?: number | null;
  detraccion?: ModoDetraccion;
}

export type ClienteFacturacionUpdate = Partial<ClienteFacturacionCreate>;

export interface ItemPreliminarSolicitud {
  descripcion: string;
  /** Valor unitario SIN IGV, como texto decimal. */
  valor_unitario: string;
  cantidad?: string;
  unidad?: string;
}

interface CondicionesPreliminar {
  cliente_id?: number;
  cliente?: ClienteFacturacionCreate;
  guardar_cliente?: boolean;
  formato?: FormatoPreliminar;
  fecha_emision?: string | null;
  forma_pago?: FormaPago;
  /** Omitido = el plazo del cliente; null = el mismo día del mes siguiente. */
  dias_credito?: number | null;
  fecha_vencimiento?: string | null;
  observacion?: string | null;
  detraccion?: { aplica?: ModoDetraccion | null; porcentaje?: string | null } | null;
}

/** `POST /api/preliminares`, `/calcular` y `/vista-previa` (ítems a mano). */
export interface PreliminarSolicitud extends CondicionesPreliminar {
  items: ItemPreliminarSolicitud[];
}

/** `POST /api/preliminares/desde-calendario` y su `/vista-previa`. */
export interface DesdeCalendarioSolicitud extends CondicionesPreliminar {
  tipo: TipoServicio;
  desde?: string | null;
  hasta?: string | null;
  semanas?: number[] | null;
  anio?: number | null;
  bus_ids?: number[] | null;
  /** Valor de venta SIN IGV escrito a mano: reemplaza al del calendario. */
  monto?: string | null;
  excluir_ingresos?: number[] | null;
  descripcion?: string | null;
  solo_calculo?: boolean;
}

export interface ItemPreliminarCalculado {
  numero: number;
  cantidad: string;
  unidad: string;
  descripcion: string;
  valor_unitario: string;
  valor_venta: string;
}

export interface DetraccionCalculada {
  porcentaje: string;
  monto: string;
  codigo_bien_servicio: string;
  bien_servicio: string;
  codigo_medio_pago: string;
  medio_pago: string;
  cuenta_banco_nacion: string | null;
  leyenda: string;
}

export interface CuotaCalculada {
  numero: number;
  fecha_vencimiento: string;
  monto: string;
}

/** Montos y textos calculados por el backend. */
export interface PreliminarCalculado {
  numero_texto: string;
  fecha_emision: string;
  moneda: string;
  items: ItemPreliminarCalculado[];
  sub_total_ventas: string;
  valor_venta: string;
  igv_porcentaje: string;
  igv: string;
  importe_total: string;
  total_en_letras: string;
  detraccion: DetraccionCalculada | null;
  forma_pago: FormaPago;
  monto_neto_pendiente: string;
  cuotas: CuotaCalculada[];
  avisos: string[];
}

export interface IngresoIncluido {
  id: number;
  fecha: string;
  bus: string;
  placa: string;
  descripcion: string;
  monto: string;
}

export interface DetalleBusCalendario {
  bus_id: number;
  alias: string;
  placa: string;
  dias_trabajados?: number;
  ingresos_extra?: number;
  monto: string;
}

/** Lo que se tomó del calendario (`/desde-calendario`). */
export interface CalendarioPreliminar {
  tipo: TipoServicio;
  desde: string;
  hasta: string;
  semanas: number[] | null;
  monto: string;
  monto_calendario: string;
  unidades: string[];
  detalle_por_bus: DetalleBusCalendario[];
  avisos: string[];
  ingresos_incluidos?: IngresoIncluido[];
}

/** La entrada guardada de una preliminar (la que se usa para dibujar el PDF). */
export interface PreliminarEntradaGuardada {
  numero_preliminar: number | null;
  formato?: FormatoPreliminar;
  cliente: { ruc: string; razon_social: string; direccion: string };
  fecha_emision: string;
  items: { cantidad: string; unidad: string; descripcion: string; valor_unitario: string }[];
  detraccion?: { aplica?: ModoDetraccion } | null;
  forma_pago?: FormaPago;
  dias_credito?: number | null;
  fecha_vencimiento?: string | null;
  cuotas?: { fecha_vencimiento: string; monto: string }[] | null;
  observacion?: string | null;
}

export interface CalculoPreliminarRespuesta {
  entrada: PreliminarEntradaGuardada;
  calculo: PreliminarCalculado;
  /** Datos del emisor que faltan para generar (p. ej. "cuenta_detracciones"). */
  faltantes: string[];
  calendario?: CalendarioPreliminar | null;
}

export interface PreliminarResumen {
  id: number;
  numero: number;
  numero_texto: string;
  formato: FormatoPreliminar;
  cliente_id: number | null;
  cliente_ruc: string;
  cliente_razon_social: string;
  fecha_emision: string;
  descripcion: string;
  valor_venta: string;
  igv: string;
  importe_total: string;
  detraccion_monto: string | null;
  neto_pendiente: string;
  origen: OrigenPreliminar | string;
  created_at: string;
  pdf_url: string;
}

export interface PreliminarDetalle extends PreliminarResumen {
  entrada: PreliminarEntradaGuardada;
  calculo: PreliminarCalculado;
}

export interface PreliminarGenerada extends PreliminarDetalle {
  download_id: string;
  download_url: string;
  filename: string;
  size_bytes: number;
  calendario?: CalendarioPreliminar | null;
}
