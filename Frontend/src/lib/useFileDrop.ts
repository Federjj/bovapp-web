import {
  useCallback,
  useRef,
  useState,
  type DragEvent as ReactDragEvent,
} from "react";

export interface FileDropHandlers {
  onDragEnter: (e: ReactDragEvent) => void;
  onDragLeave: (e: ReactDragEvent) => void;
  onDragOver: (e: ReactDragEvent) => void;
  onDrop: (e: ReactDragEvent) => void;
}

/** Hook compartido para zonas de drop de archivos. `over` indica si hay un
 * archivo siendo arrastrado encima (para mostrar overlay/feedback visual).
 * Maneja correctamente dragenter/dragleave anidados con un contador. */
export function useFileDrop(onFile: (file: File) => void): {
  over: boolean;
  handlers: FileDropHandlers;
} {
  const [over, setOver] = useState(false);
  const counter = useRef(0);

  const hasFiles = (e: ReactDragEvent) =>
    Array.from(e.dataTransfer.types).includes("Files");

  const onDragEnter = useCallback((e: ReactDragEvent) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    counter.current += 1;
    setOver(true);
  }, []);
  const onDragLeave = useCallback((e: ReactDragEvent) => {
    e.preventDefault();
    counter.current = Math.max(0, counter.current - 1);
    if (counter.current === 0) setOver(false);
  }, []);
  const onDragOver = useCallback((e: ReactDragEvent) => {
    if (hasFiles(e)) e.preventDefault();
  }, []);
  const onDrop = useCallback(
    (e: ReactDragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      counter.current = 0;
      setOver(false);
      const file = e.dataTransfer.files?.[0];
      if (file) onFile(file);
    },
    [onFile]
  );

  return { over, handlers: { onDragEnter, onDragLeave, onDragOver, onDrop } };
}
