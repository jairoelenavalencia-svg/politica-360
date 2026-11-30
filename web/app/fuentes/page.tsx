import type { Metadata } from "next";
import { estadoFuentes, volumenFuente } from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { hace } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Fuentes y actualizaciones" };

/**
 * Página de fuentes.
 *
 * Incluye a propósito las fuentes que NO funcionan. Una plataforma que solo
 * enseña lo que le sale bien no es transparente: si el Congreso bloquea el
 * acceso automatizado, el lector merece saberlo.
 */

const FUENTES_PENDIENTES = [
  {
    nombre: "Congreso de los Diputados",
    estado: "Bloqueado",
    detalle:
      "Publica datos abiertos en XML, JSON y CSV, pero su servidor rechaza " +
      "las peticiones automatizadas desde servidores. No falsificamos la " +
      "identidad del programa para saltarnos ese control: estamos buscando " +
      "una vía legítima.",
  },
  {
    nombre: "Senado",
    estado: "Sin verificar",
    detalle: "No se ha podido comprobar todavía qué datos publica ni cómo.",
  },
  {
    nombre: "Plataforma de Contratación del Sector Público",
    estado: "Por confirmar",
    detalle:
      "La dirección de descarga documentada no devolvió el fichero esperado. " +
      "Pendiente de localizar la vía correcta.",
  },
  {
    nombre: "Banco de España · Portal de Transparencia · Tribunal de Cuentas",
    estado: "Pendiente",
    detalle: "Previstas, aún sin verificar.",
  },
];

export default async function Fuentes() {
  const disponible = await bdDisponible();
  const fuentes = disponible ? await estadoFuentes() : [];

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Fuentes y actualizaciones
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          De dónde procede cada dato, cuándo se consultó por última vez y en qué
          condiciones se puede reutilizar.
        </p>
      </header>

      <section className="mb-8">
        <h2 className="mb-3 text-sm font-semibold tracking-wide text-pizarra-500 uppercase">
          En funcionamiento
        </h2>
        {fuentes.length === 0 ? (
          <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-6 text-sm text-pizarra-500">
            Ninguna fuente registrada todavía.
          </p>
        ) : (
          <ul className="space-y-4">
            {fuentes.map((f) => (
              <li
                key={f.codigo}
                className="rounded-xl border border-pizarra-200 bg-white p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold text-pizarra-900">{f.nombre}</h3>
                    <p className="mt-0.5 text-sm text-pizarra-500">
                      {f.organismo}
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                      f.ultimo_estado === "ok"
                        ? "bg-verde-100 text-verde-600"
                        : f.ultimo_estado === "error"
                          ? "bg-rojo-100 text-rojo-600"
                          : "bg-ambar-100 text-ambar-900"
                    }`}
                  >
                    {f.ultimo_estado === "ok"
                      ? "Funcionando"
                      : f.ultimo_estado === "error"
                        ? "Con errores"
                        : (f.ultimo_estado ?? "Sin datos")}
                  </span>
                </div>

                <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-xs tracking-wide text-pizarra-500 uppercase">
                      Última consulta correcta
                    </dt>
                    <dd className="mt-0.5 font-medium text-pizarra-900">
                      {hace(f.ultima_consulta_ok)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs tracking-wide text-pizarra-500 uppercase">
                      Información recopilada
                    </dt>
                    <dd className="mt-0.5 font-medium text-pizarra-900">
                      {volumenFuente(f)}
                    </dd>
                  </div>
                </dl>

                {f.condiciones_reutilizacion && (
                  <div className="mt-4 rounded-lg border border-ambar-500/40 bg-ambar-100/50 px-4 py-3">
                    <p className="text-xs font-semibold tracking-wide text-ambar-900 uppercase">
                      Condiciones de reutilización
                    </p>
                    <p className="mt-1 text-sm leading-relaxed text-pizarra-700">
                      {f.condiciones_reutilizacion}
                    </p>
                    {f.url_condiciones && (
                      <a
                        href={f.url_condiciones}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1.5 inline-block text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
                      >
                        Aviso legal del organismo ↗
                      </a>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2 className="mb-1 text-sm font-semibold tracking-wide text-pizarra-500 uppercase">
          Todavía no disponibles
        </h2>
        <p className="mb-3 max-w-2xl text-sm text-pizarra-500">
          Fuentes previstas que aún no aportan datos, y por qué.
        </p>
        <ul className="space-y-3">
          {FUENTES_PENDIENTES.map((f) => (
            <li
              key={f.nombre}
              className="rounded-xl border border-pizarra-200 bg-white p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold text-pizarra-900">{f.nombre}</h3>
                <span className="rounded-full bg-pizarra-100 px-2.5 py-1 text-xs font-medium text-pizarra-700">
                  {f.estado}
                </span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-pizarra-700">
                {f.detalle}
              </p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
