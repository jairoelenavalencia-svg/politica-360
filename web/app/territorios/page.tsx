import type { Metadata } from "next";
import {
  comparativaTerritorial,
  normativaAutonomica,
  senadoresPorCircunscripcion,
} from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { conUnidad, fechaCorta, nombrePeriodo, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "España por territorios" };

export default async function Territorios() {
  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde.
      </p>
    );
  }

  const [paro, normativa, circunscripciones] = await Promise.all([
    comparativaTerritorial("tasa_paro_territorio"),
    normativaAutonomica(),
    senadoresPorCircunscripcion(),
  ]);

  // Una comparativa solo vale si todos los territorios son del mismo periodo.
  const periodos = new Set(paro.map((p) => p.periodo));
  const mismoPeriodo = periodos.size <= 1;
  const ordenados = [...paro].sort((a, b) => Number(b.valor) - Number(a.valor));
  const maximo = Math.max(...ordenados.map((p) => Number(p.valor)), 0);
  const referencia = paro.find((p) => p.territorio === "Total Nacional");

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          España por territorios
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Indicadores comparables entre comunidades autónomas, normativa
          autonómica y representación territorial en el Senado.
        </p>
      </header>

      <div className="mb-8 rounded-xl border border-marino-900/15 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Cómo leer una comparativa entre territorios
        </h2>
        <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-pizarra-700">
          <li>
            · Todos los valores son del <strong>mismo indicador, la misma
            fuente y el mismo periodo</strong>. Comparar trimestres distintos
            daría diferencias que no existen.
          </li>
          <li>
            · Se ordenan por el valor del dato, de mayor a menor. Es el único
            criterio: no hay ninguna ordenación por territorio ni por quién
            gobierna en él.
          </li>
          <li>
            · Una cifra más alta o más baja{" "}
            <strong>no dice por qué lo es</strong>. Estos datos describen, no
            explican.
          </li>
        </ul>
      </div>

      {/* Comparativa */}
      <section className="mb-10">
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Tasa de paro por comunidad autónoma
        </h2>

        {paro.length === 0 ? (
          <div className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8">
            <p className="text-center text-sm text-pizarra-500">
              Todavía no hay datos territoriales.
            </p>
            <pre className="mt-3 overflow-x-auto rounded-lg bg-pizarra-50 px-4 py-2 text-center text-xs text-pizarra-700">
              python -m politica360.cli ine
            </pre>
          </div>
        ) : (
          <>
            <p className="mb-4 text-sm text-pizarra-500">
              {mismoPeriodo
                ? `${nombrePeriodo(ordenados[0].periodo, ordenados[0].periodicidad)} · ${numero(paro.length)} territorios`
                : null}
            </p>

            {!mismoPeriodo && (
              <div className="mb-4 rounded-xl border border-ambar-500/40 bg-ambar-100/50 px-4 py-3">
                <p className="text-sm font-semibold text-ambar-900">
                  Los territorios no tienen todos el mismo periodo
                </p>
                <p className="mt-1 text-sm text-pizarra-700">
                  Esta comparativa no es fiable: hay datos de{" "}
                  {numero(periodos.size)} periodos distintos. Cada barra
                  indica el suyo.
                </p>
              </div>
            )}

            <ul className="space-y-2">
              {ordenados.map((p) => {
                const valor = Number(p.valor);
                const ancho = maximo > 0 ? (valor / maximo) * 100 : 0;
                const esNacional = p.territorio === "Total Nacional";
                return (
                  <li
                    key={p.territorio}
                    className={`rounded-lg border px-4 py-2.5 ${
                      esNacional
                        ? "border-marino-900/30 bg-marino-900/5"
                        : "border-pizarra-200 bg-white"
                    }`}
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span
                        className={`text-sm ${
                          esNacional
                            ? "font-semibold text-marino-900"
                            : "text-pizarra-900"
                        }`}
                      >
                        {esNacional ? "España (conjunto)" : p.territorio}
                      </span>
                      <span className="text-sm font-semibold text-marino-900 tabular-nums">
                        {conUnidad(p.valor, p.unidad)}
                      </span>
                    </div>
                    <div
                      className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-pizarra-100"
                      role="presentation"
                    >
                      <div
                        className={`h-full rounded-full ${
                          esNacional ? "bg-marino-900" : "bg-marino-600"
                        }`}
                        style={{ width: `${ancho}%` }}
                      />
                    </div>
                    {!mismoPeriodo && (
                      <p className="mt-1 text-xs text-pizarra-500">
                        {nombrePeriodo(p.periodo, p.periodicidad)}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>

            {referencia && (
              <p className="mt-3 text-xs text-pizarra-500">
                La barra destacada es el conjunto de España, para situar el
                resto. No es una media de las comunidades.
              </p>
            )}

            <p className="mt-3 flex flex-wrap items-center gap-x-2 text-xs text-pizarra-500">
              <span
                aria-hidden="true"
                className="inline-block h-2 w-2 rounded-full bg-ambar-500"
              />
              <span className="font-medium text-pizarra-700">
                {ordenados[0].fuente_nombre}
              </span>
              {ordenados[0].url_original && (
                <a
                  href={ordenados[0].url_original}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-2 hover:text-marino-700"
                >
                  Ver original ↗
                </a>
              )}
            </p>
          </>
        )}
      </section>

      {/* Normativa autonómica */}
      <section className="mb-10">
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Normativa autonómica y local en el BOE
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Disposiciones de comunidades autónomas y administraciones locales
          publicadas en el Boletín Oficial del Estado.
        </p>

        {normativa.length === 0 ? (
          <Vacio texto="No hay disposiciones autonómicas entre las recopiladas." />
        ) : (
          <>
            <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
              {normativa.map((n) => (
                <li
                  key={n.departamento}
                  className="flex flex-wrap items-baseline gap-x-3 px-5 py-3"
                >
                  <span className="min-w-0 flex-1 text-sm font-medium text-pizarra-900">
                    {n.departamento}
                  </span>
                  {n.ultima && (
                    <span className="text-xs text-pizarra-500 tabular-nums">
                      {fechaCorta(n.ultima)}
                    </span>
                  )}
                  <span className="shrink-0 rounded-full bg-marino-900/5 px-2.5 py-1 text-xs font-semibold text-marino-800 tabular-nums">
                    {numero(n.n_disposiciones)}
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs leading-relaxed text-pizarra-500">
              Esto es solo lo que cada comunidad publica <em>en el BOE</em>, no
              toda su actividad normativa: cada una tiene además su propio
              boletín oficial, que todavía no se recopila. Un número bajo aquí
              no significa que legisle poco.
            </p>
          </>
        )}
      </section>

      {/* Representación territorial */}
      <section>
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Representación territorial en el Senado
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Senadores por circunscripción, según los datos del Senado.
        </p>

        {circunscripciones.length === 0 ? (
          <Vacio texto="Todavía no hay senadores recopilados con circunscripción." />
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {circunscripciones.map((c) => (
              <li
                key={c.circunscripcion}
                className="flex items-baseline justify-between gap-2 rounded-lg border border-pizarra-200 bg-white px-3 py-2"
              >
                <span className="min-w-0 truncate text-sm text-pizarra-900">
                  {c.circunscripcion}
                </span>
                <span className="shrink-0 text-xs font-semibold text-marino-800 tabular-nums">
                  {numero(c.n_senadores)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8 rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-6">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Lo que todavía no está
        </h2>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-700">
          Los parlamentos y gobiernos autonómicos, los boletines oficiales de
          cada comunidad, las diputaciones y los ayuntamientos. Son diecisiete
          parlamentos y miles de municipios, cada uno con sus propias fuentes:
          es un proyecto en sí mismo y se añadirá por partes, no de golpe.
        </p>
      </section>
    </div>
  );
}

function Vacio({ texto }: { texto: string }) {
  return (
    <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
      {texto}
    </p>
  );
}
