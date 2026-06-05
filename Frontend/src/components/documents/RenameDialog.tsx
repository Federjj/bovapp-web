/** RenameDialog (Fase 13.4.J — long-press → rename).
 *
 * Mini-modal genérico para renombrar una carpeta o un documento. Se reúsa
 * para ambos casos para no duplicar UI.
 *
 *  - title: "Renombrar carpeta" / "Renombrar documento"
 *  - initialName: nombre actual (pre-rellenado, seleccionado al abrir)
 *  - onSubmit(newName): callback con el nuevo nombre trimmed
 *  - submitting: muestra spinner y disable
 *  - error: mensaje de error si falla la mutation
 */
import { useEffect, useRef, useState } from "react";
import { Loader2, Pencil } from "lucide-react";
import { Button, ModalShell } from "@/components/ui";

export default function RenameDialog({
  open,
  title,
  initialName,
  onSubmit,
  onClose,
  submitting,
  error,
}: {
  open: boolean;
  title: string;
  initialName: string;
  onSubmit: (name: string) => void;
  onClose: () => void;
  submitting: boolean;
  error?: string | null;
}) {
  const [name, setName] = useState(initialName);
  const inputRef = useRef<HTMLInputElement>(null);

  // Resetear nombre y enfocar al abrir.
  useEffect(() => {
    if (open) {
      setName(initialName);
      // Microtask para que el input esté montado.
      setTimeout(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      }, 50);
    }
  }, [open, initialName]);

  const trimmed = name.trim();
  const canSubmit = trimmed.length > 0 && trimmed !== initialName && !submitting;

  return (
    <ModalShell open={open} onClose={onClose} zIndex={120}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) onSubmit(trimmed);
        }}
        className="w-[440px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden"
      >
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-md bg-brand-50 grid place-items-center text-brand">
            <Pencil size={15} strokeWidth={2.2} />
          </div>
          <h3 className="m-0 text-[17px] font-bold text-ink tracking-tightest">
            {title}
          </h3>
        </div>
        <div className="px-6 py-5 flex flex-col gap-3">
          <label className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.07em]">
            Nombre
          </label>
          <input
            ref={inputRef}
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={submitting}
            placeholder="Escribe el nombre…"
            className="w-full px-3 py-2 rounded-md border border-line-2 bg-bg-deep text-[14px] text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
          />
          {error && (
            <span className="text-[12.5px] text-not-worked-strong">
              {error}
            </span>
          )}
        </div>
        <div className="px-6 pb-5 flex gap-2 justify-end">
          <Button
            variant="secondary"
            type="button"
            onClick={onClose}
            disabled={submitting}
          >
            Cancelar
          </Button>
          <Button
            variant="primary"
            type="submit"
            disabled={!canSubmit}
            icon={
              submitting ? <Loader2 size={14} className="animate-spin" /> : null
            }
          >
            {submitting ? "Guardando…" : "Renombrar"}
          </Button>
        </div>
      </form>
    </ModalShell>
  );
}
