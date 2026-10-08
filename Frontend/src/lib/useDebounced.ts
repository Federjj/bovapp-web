import { useEffect, useState } from "react";

/** Devuelve `valor` cuando deja de cambiar durante `ms` milisegundos.
 *  Sirve para no pedir un cálculo al backend con cada tecla. */
export function useDebounced<T>(valor: T, ms = 450): T {
  const [actual, setActual] = useState(valor);
  useEffect(() => {
    const t = window.setTimeout(() => setActual(valor), ms);
    return () => window.clearTimeout(t);
  }, [valor, ms]);
  return actual;
}
