/** Formateo de cifras y fechas en castellano. */

export function numero(valor: number | string, decimales?: number): string {
  const n = typeof valor === "string" ? Number(valor) : valor;
  if (!Number.isFinite(n)) return "—";
  return n.toLocaleString("es-ES", {
    minimumFractionDigits: decimales ?? 0,
    maximumFractionDigits: decimales ?? (Number.isInteger(n) ? 0 : 2),
  });
}

/** Cifras grandes abreviadas: 49.618.622 → "49,6 M". */
export function numeroCorto(valor: number | string): string {
  const n = typeof valor === "string" ? Number(valor) : valor;
  if (!Number.isFinite(n)) return "—";
  if (Math.abs(n) >= 1_000_000_000)
    return `${(n / 1_000_000_000).toLocaleString("es-ES", { maximumFractionDigits: 1 })} MM`;
  if (Math.abs(n) >= 1_000_000)
    return `${(n / 1_000_000).toLocaleString("es-ES", { maximumFractionDigits: 1 })} M`;
  if (Math.abs(n) >= 10_000)
    return `${(n / 1000).toLocaleString("es-ES", { maximumFractionDigits: 0 })} mil`;
  return numero(n);
}

export function conUnidad(valor: number | string, unidad: string | null): string {
  const n = typeof valor === "string" ? Number(valor) : valor;
  if (!Number.isFinite(n)) return "—";
  if (unidad === "Porcentaje") return `${numero(n, 1).replace(/,0$/, "")} %`;
  if (unidad === "Personas") return numeroCorto(n);
  return numero(n, 2);
}

export function fechaLarga(valor: string | null | undefined): string | null {
  if (!valor) return null;
  const f = new Date(valor);
  if (Number.isNaN(f.getTime())) return null;
  return f.toLocaleDateString("es-ES", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

export function fechaCorta(valor: string | null | undefined): string | null {
  if (!valor) return null;
  const f = new Date(valor);
  if (Number.isNaN(f.getTime())) return null;
  return f.toLocaleDateString("es-ES", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

/**
 * Nombre del periodo según su periodicidad.
 * El dato trimestral se guarda con la fecha de INICIO del trimestre, así que
 * el 1 de julio es el tercer trimestre.
 */
export function nombrePeriodo(
  periodo: string,
  periodicidad: string | null,
): string {
  const f = new Date(periodo);
  if (Number.isNaN(f.getTime())) return periodo;
  const anyo = f.getUTCFullYear();
  const mes = f.getUTCMonth();

  if (periodicidad === "trimestral") {
    return `${["1.er", "2.º", "3.er", "4.º"][Math.floor(mes / 3)]} trimestre de ${anyo}`;
  }
  if (periodicidad === "mensual") {
    const nombre = f.toLocaleDateString("es-ES", {
      month: "long",
      timeZone: "UTC",
    });
    return `${nombre} de ${anyo}`;
  }
  if (periodicidad === "semestral" || periodicidad === "anual") {
    return `${f.toLocaleDateString("es-ES", { day: "numeric", month: "long", timeZone: "UTC" })} de ${anyo}`;
  }
  return fechaCorta(periodo) ?? periodo;
}

/** Hace legible "hace cuánto" se consultó una fuente. */
export function hace(valor: string | null | undefined): string {
  if (!valor) return "nunca";
  const f = new Date(valor);
  if (Number.isNaN(f.getTime())) return "fecha desconocida";
  const minutos = Math.floor((Date.now() - f.getTime()) / 60000);
  if (minutos < 1) return "hace menos de un minuto";
  if (minutos < 60) return `hace ${minutos} min`;
  const horas = Math.floor(minutos / 60);
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.floor(horas / 24);
  if (dias === 1) return "ayer";
  if (dias < 31) return `hace ${dias} días`;
  return fechaCorta(valor) ?? "—";
}
