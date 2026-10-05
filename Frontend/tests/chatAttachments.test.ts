/**
 * Pruebas de `suggestAttachmentKind` (`src/components/chat/ChatInput.tsx`):
 * la sugerencia automática del tipo de adjunto en el chat de Sia según el
 * archivo (imágenes → factura, ofimática → documento, PDF/XML/otros →
 * neutral para que el usuario elija). Solo se importa la función; no se
 * renderiza el componente.
 */
import { describe, expect, it } from "vitest";
import { suggestAttachmentKind } from "@/components/chat/ChatInput";

const archivo = (nombre: string, tipo = "") => new File(["x"], nombre, { type: tipo });

describe("suggestAttachmentKind", () => {
  it("las fotos se sugieren como factura, por extensión o por tipo MIME", () => {
    expect(suggestAttachmentKind(archivo("boleta.JPG"))).toBe("factura");
    expect(suggestAttachmentKind(archivo("IMG_2031.heic"))).toBe("factura");
    expect(suggestAttachmentKind(archivo("captura", "image/png"))).toBe("factura");
    expect(suggestAttachmentKind(archivo("foto.bin", "image/webp"))).toBe("factura");
  });

  it("Word, Excel y PowerPoint se sugieren como documento", () => {
    expect(suggestAttachmentKind(archivo("contrato.docx"))).toBe("document");
    expect(suggestAttachmentKind(archivo("reporte.XLSX"))).toBe("document");
    expect(suggestAttachmentKind(archivo("macro.xlsm"))).toBe("document");
    expect(suggestAttachmentKind(archivo("antiguo.xls"))).toBe("document");
    expect(suggestAttachmentKind(archivo("presentacion.pptx"))).toBe("document");
  });

  it("PDF y XML quedan neutrales: pueden ser factura o documento", () => {
    expect(suggestAttachmentKind(archivo("F001-123.pdf", "application/pdf"))).toBe("neutral");
    expect(suggestAttachmentKind(archivo("F001-123.xml", "text/xml"))).toBe("neutral");
  });

  it("archivos sin extensión reconocible quedan neutrales", () => {
    expect(suggestAttachmentKind(archivo("notas"))).toBe("neutral");
    expect(suggestAttachmentKind(archivo("datos.csv", "text/csv"))).toBe("neutral");
  });

  it("solo cuenta la última extensión", () => {
    expect(suggestAttachmentKind(archivo("foto.jpg.pdf", "application/pdf"))).toBe("neutral");
    expect(suggestAttachmentKind(archivo("informe.pdf.docx"))).toBe("document");
  });
});
