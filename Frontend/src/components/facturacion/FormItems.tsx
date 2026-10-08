/** Origen "Escribir a mano": los ítems de la preliminar.
 *
 * Cada ítem: descripción, cantidad, unidad y valor unitario SIN IGV. El valor
 * de venta de cada línea lo calcula el backend y se muestra debajo cuando el
 * resumen está al día.
 */
import { useId } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { ItemPreliminarCalculado } from "@/lib/types";
import { type FormPreliminar, type ItemForm, itemVacio, soles } from "@/lib/preliminares";
import { Campo, ayudaId, inputCls } from "./shared";

export default function FormItems({
  form,
  cambiar,
  errores,
  calculados,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  errores: Record<string, string>;
  /** Ítems calculados por el backend (mismo orden), si el resumen está al día. */
  calculados: ItemPreliminarCalculado[] | null;
}) {
  const id = useId();
  const cambiarItem = (clave: string, parche: Partial<ItemForm>) =>
    cambiar({ items: form.items.map((it) => (it.clave === clave ? { ...it, ...parche } : it)) });
  const quitar = (clave: string) => cambiar({ items: form.items.filter((it) => it.clave !== clave) });

  return (
    <div className="flex flex-col gap-3">
      <ol className="m-0 p-0 list-none flex flex-col gap-3">
        {form.items.map((item, i) => {
          const base = `${id}-${item.clave}`;
          const e = (campo: string) => errores[`items.${i}.${campo}`];
          return (
            <li key={item.clave} className="rounded-[14px] border border-line-2 bg-surface-2 p-3 sm:p-4 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-bold text-fg-2">Ítem {i + 1}</span>
                {form.items.length > 1 && (
                  <button
                    type="button"
                    onClick={() => quitar(item.clave)}
                    aria-label={`Quitar el ítem ${i + 1}`}
                    className="pressable inline-flex items-center gap-1 h-8 px-2 rounded-md text-[12.5px] font-semibold text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg"
                  >
                    <Trash2 size={14} aria-hidden /> Quitar
                  </button>
                )}
              </div>
              <Campo id={`${base}-descripcion`} label="Descripción" error={e("descripcion")}>
                <textarea
                  id={`${base}-descripcion`}
                  value={item.descripcion}
                  onChange={(ev) => cambiarItem(item.clave, { descripcion: ev.target.value })}
                  data-campo={`items.${item.clave}.descripcion`}
                  rows={3}
                  maxLength={2000}
                  placeholder="POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES…"
                  aria-invalid={!!e("descripcion")}
                  aria-describedby={ayudaId(`${base}-descripcion`)}
                  className={inputCls(e("descripcion"), "resize-y")}
                />
              </Campo>
              <div className="grid grid-cols-2 sm:grid-cols-[110px_140px_minmax(0,1fr)] gap-3">
                <Campo id={`${base}-cantidad`} label="Cantidad" error={e("cantidad")}>
                  <input
                    id={`${base}-cantidad`}
                    value={item.cantidad}
                    onChange={(ev) => cambiarItem(item.clave, { cantidad: ev.target.value })}
                    data-campo={`items.${item.clave}.cantidad`}
                    inputMode="decimal"
                    aria-invalid={!!e("cantidad")}
                    aria-describedby={ayudaId(`${base}-cantidad`)}
                    className={inputCls(e("cantidad"), "font-mono tabular")}
                  />
                </Campo>
                <Campo id={`${base}-unidad`} label="Unidad" error={e("unidad")}>
                  <input
                    id={`${base}-unidad`}
                    value={item.unidad}
                    onChange={(ev) => cambiarItem(item.clave, { unidad: ev.target.value.toUpperCase() })}
                    data-campo={`items.${item.clave}.unidad`}
                    maxLength={20}
                    aria-invalid={!!e("unidad")}
                    aria-describedby={ayudaId(`${base}-unidad`)}
                    className={inputCls(e("unidad"))}
                  />
                </Campo>
                <Campo
                  id={`${base}-valor`}
                  label="Valor unitario sin IGV"
                  error={e("valor_unitario")}
                  className="col-span-2 sm:col-span-1"
                  hint={calculados?.[i] ? `Valor de venta: ${soles(calculados[i].valor_venta)}` : undefined}
                >
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3 text-[13px] font-mono pointer-events-none" aria-hidden>
                      S/
                    </span>
                    <input
                      id={`${base}-valor`}
                      value={item.valor_unitario}
                      onChange={(ev) => cambiarItem(item.clave, { valor_unitario: ev.target.value })}
                      data-campo={`items.${item.clave}.valor_unitario`}
                      inputMode="decimal"
                      autoComplete="off"
                      placeholder="0.00"
                      aria-invalid={!!e("valor_unitario")}
                      aria-describedby={ayudaId(`${base}-valor`)}
                      className={inputCls(e("valor_unitario"), "pl-9 font-mono tabular")}
                    />
                  </div>
                </Campo>
              </div>
            </li>
          );
        })}
      </ol>
      <button
        type="button"
        onClick={() => cambiar({ items: [...form.items, itemVacio()] })}
        disabled={form.items.length >= 200}
        className="pressable self-start inline-flex items-center gap-1.5 h-10 px-3.5 rounded-md border border-dashed border-line-2 text-[13px] font-semibold text-fg-1 hover:bg-surface-2 hover:border-brand outline-none focus-visible:shadow-ring-focus disabled:opacity-40"
      >
        <Plus size={15} aria-hidden /> Agregar ítem
      </button>
    </div>
  );
}
