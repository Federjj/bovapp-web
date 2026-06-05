/** useLongPress (Fase 13.4.J — mobile UX).
 *
 * Detecta una pulsación larga (touch o mouse) y dispara `onLongPress` con
 * la posición del puntero/dedo. También soporta right-click en desktop
 * como atajo equivalente.
 *
 * Uso (importante: el hook NO incluye onClick en handlers para que no
 * pise el onClick original de la card; el caller combina manualmente):
 *
 *   const longPress = useLongPress((pos) => openContextMenu(pos));
 *   <button
 *     {...longPress.handlers}
 *     onClick={(e) => {
 *       // Si el long-press disparó, suprimimos este click sintético.
 *       if (longPress.consumeClick()) { e.preventDefault(); return; }
 *       onOpen();
 *     }}
 *   >
 *
 * Comportamiento:
 *  - Touch: 500ms manteniendo el dedo → dispara. Si el dedo se mueve más
 *    de 10px o se levanta antes, se cancela y `consumeClick()` devuelve
 *    false (el tap normal sigue su curso).
 *  - Mouse: 500ms manteniendo el botón → dispara. Right-click dispara
 *    inmediatamente (con preventDefault del menú nativo).
 *  - `consumeClick()` devuelve true UNA sola vez si el último gesto fue
 *    un long-press exitoso, y se resetea automáticamente. Permite al
 *    caller decidir si ejecutar su handler normal o suprimirlo.
 */
import { useCallback, useRef, useState } from "react";

const DELAY_MS = 500;
const MOVE_THRESHOLD_PX = 10;

export interface LongPressPosition {
  x: number;
  y: number;
}

export function useLongPress(onLongPress: (pos: LongPressPosition) => void) {
  const timerRef = useRef<number | null>(null);
  const startPosRef = useRef<LongPressPosition | null>(null);
  const firedRef = useRef(false);
  // Estado para que el componente que usa el hook pueda dar feedback visual
  // (ej. scale-95 mientras se mantiene el dedo apretado).
  const [pressing, setPressing] = useState(false);

  const cancel = useCallback(() => {
    if (timerRef.current != null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setPressing(false);
    startPosRef.current = null;
  }, []);

  const start = useCallback(
    (pos: LongPressPosition) => {
      cancel();
      firedRef.current = false;
      startPosRef.current = pos;
      setPressing(true);
      timerRef.current = window.setTimeout(() => {
        firedRef.current = true;
        setPressing(false);
        onLongPress(pos);
      }, DELAY_MS);
    },
    [cancel, onLongPress],
  );

  return {
    pressing,
    /** Devuelve true UNA sola vez si el último gesto disparó un long-press,
     *  y se resetea al instante. El caller usa esto para saber si debe
     *  ignorar el siguiente onClick (sintético) o ejecutar su handler. */
    consumeClick: (): boolean => {
      if (firedRef.current) {
        firedRef.current = false;
        return true;
      }
      return false;
    },
    handlers: {
      onTouchStart: (e: React.TouchEvent) => {
        const t = e.touches[0];
        if (!t) return;
        start({ x: t.clientX, y: t.clientY });
      },
      onTouchMove: (e: React.TouchEvent) => {
        const t = e.touches[0];
        const sp = startPosRef.current;
        if (!t || !sp) return;
        if (
          Math.abs(t.clientX - sp.x) > MOVE_THRESHOLD_PX ||
          Math.abs(t.clientY - sp.y) > MOVE_THRESHOLD_PX
        ) {
          cancel();
        }
      },
      onTouchEnd: cancel,
      onTouchCancel: cancel,
      onMouseDown: (e: React.MouseEvent) => {
        // Solo botón principal (left-click) inicia long-press.
        if (e.button !== 0) return;
        start({ x: e.clientX, y: e.clientY });
      },
      onMouseUp: cancel,
      onMouseLeave: cancel,
      onContextMenu: (e: React.MouseEvent) => {
        // Right-click en desktop = atajo directo al menú contextual.
        e.preventDefault();
        cancel();
        firedRef.current = true;
        onLongPress({ x: e.clientX, y: e.clientY });
      },
    },
  };
}
