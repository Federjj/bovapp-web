import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Bus } from "@/lib/types";
import { Button, IconButton } from "@/components/ui";

export default function BusModal({
  bus,
  onClose,
}: {
  bus: Bus | null; // null = crear, Bus = editar
  onClose: () => void;
}) {
  const isEdit = bus !== null;
  const [placa, setPlaca] = useState(bus?.placa ?? "");
  const [alias, setAlias] = useState(bus?.alias ?? "");
  const [modelo, setModelo] = useState(bus?.modelo ?? "");

  useEffect(() => {
    setPlaca(bus?.placa ?? "");
    setAlias(bus?.alias ?? "");
    setModelo(bus?.modelo ?? "");
  }, [bus]);

  const queryClient = useQueryClient();

  const create = useMutation({
    mutationFn: () =>
      api.createBus({ placa: placa.trim(), alias: alias.trim(), modelo: modelo.trim() || null }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      onClose();
    },
  });

  const update = useMutation({
    mutationFn: () =>
      api.updateBus(bus!.id, {
        placa: placa.trim(),
        alias: alias.trim(),
        modelo: modelo.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  const mutation = isEdit ? update : create;
  const canSubmit = placa.trim().length > 0 && alias.trim().length > 0;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    mutation.mutate();
  };

  const inputCls =
    "w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg text-sm text-fg-1 focus:outline-none focus:border-brand";

  const errorMessage = mutation.error?.message ?? null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/45" />
      <form
        onSubmit={submit}
        className="relative w-[440px] max-w-[95vw] bg-surface rounded-lg p-6 shadow-3"
      >
        <div className="flex items-center justify-between mb-5">
          <h3 className="m-0 text-[22px] font-bold">
            {isEdit ? "Editar bus" : "Agregar bus"}
          </h3>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        <div className="flex flex-col gap-4">
          <label className="block">
            <span className="text-xs font-semibold text-fg-2">Placa</span>
            <input
              className={`${inputCls} mt-1 font-mono uppercase`}
              value={placa}
              onChange={(e) => setPlaca(e.target.value.toUpperCase())}
              placeholder="K1R-417"
              maxLength={20}
              autoFocus
            />
          </label>

          <label className="block">
            <span className="text-xs font-semibold text-fg-2">Alias</span>
            <input
              className={`${inputCls} mt-1 font-mono lowercase`}
              value={alias}
              onChange={(e) => setAlias(e.target.value.toLowerCase())}
              placeholder="k1r"
              maxLength={20}
            />
            <span className="text-[11px] text-fg-3 mt-1 block">
              Como te referís al bus al hablar (ej: "k1r").
            </span>
          </label>

          <label className="block">
            <span className="text-xs font-semibold text-fg-2">Modelo (opcional)</span>
            <input
              className={`${inputCls} mt-1`}
              value={modelo}
              onChange={(e) => setModelo(e.target.value)}
              placeholder="Mercedes Sprinter"
              maxLength={100}
            />
          </label>
        </div>

        {errorMessage && (
          <div className="text-sm text-not-worked-strong mt-4">{errorMessage}</div>
        )}

        <div className="flex gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} className="flex-1 justify-center">
            Cancelar
          </Button>
          <Button
            variant="primary"
            type="submit"
            icon={<Check size={16} />}
            disabled={!canSubmit || mutation.isPending}
            className="flex-1 justify-center"
          >
            {mutation.isPending ? "Guardando…" : isEdit ? "Guardar" : "Crear"}
          </Button>
        </div>
      </form>
    </div>
  );
}
