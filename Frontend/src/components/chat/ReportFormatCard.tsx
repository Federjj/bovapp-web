import { FileText, Layers, Sparkles } from "lucide-react";

/** Tarjeta que aparece en el chat cuando Sia llama a `ask_report_format`.
 * Muestra 3 botones para que el usuario elija formato de reporte; al cliquear
 * uno envía un mensaje automático al chat con la elección. */
export default function ReportFormatCard({
  topic,
  disabled = false,
  onChoose,
}: {
  topic: string;
  /** Si ya se respondió a esta tarjeta o el chat está procesando, evitar re-clicks. */
  disabled?: boolean;
  /** Envía el mensaje al chat con la elección. */
  onChoose: (message: string) => void;
}) {
  const Option = ({
    icon,
    title,
    desc,
    onClick,
  }: {
    icon: React.ReactNode;
    title: string;
    desc: string;
    onClick: () => void;
  }) => (
    <button
      onClick={onClick}
      disabled={disabled}
      className="flex items-start gap-3 p-3 rounded-lg border border-line bg-bg hover:border-brand-200 hover:bg-brand-50/40 transition-colors text-left w-full disabled:opacity-50 disabled:cursor-not-allowed"
    >
      <div className="text-brand mt-0.5 flex-none">{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-bold text-fg-1">{title}</div>
        <div className="text-xs text-fg-3 mt-0.5">{desc}</div>
      </div>
    </button>
  );

  return (
    <div className="bg-surface border border-line rounded-[14px] shadow-1 p-4 flex flex-col gap-3 w-full max-w-[480px] min-w-0">
      <div className="flex flex-col gap-0.5">
        <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
          ¿Cómo lo quieres?
        </span>
        <span className="text-sm text-fg-1 truncate" title={topic}>
          {topic}
        </span>
      </div>
      <div className="flex flex-col gap-2">
        <Option
          icon={<Layers size={18} />}
          title="Presentación con slides"
          desc="Carrusel inline + descarga en PDF o PPTX."
          onClick={() =>
            onChoose(`Genera las slides para ${topic.toLowerCase()}.`)
          }
        />
        <Option
          icon={<FileText size={18} />}
          title="Documento formal con membrete"
          desc="DOCX editable + PDF con la hoja membretada de tu empresa."
          onClick={() =>
            onChoose(
              `Genera un documento formal con membrete para ${topic.toLowerCase()}.`
            )
          }
        />
        <Option
          icon={<Sparkles size={18} />}
          title="Ambos"
          desc="Te genero la presentación Y el documento formal en este mismo turno."
          onClick={() =>
            onChoose(
              `Genera tanto las slides como el documento formal con membrete para ${topic.toLowerCase()}.`
            )
          }
        />
      </div>
    </div>
  );
}
