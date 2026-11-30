import type { Metadata } from "next";
import { indicadoresDestacados, serieHistorica } from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import GraficoLinea from "@/componentes/GraficoLinea";
import SelloFuente from "@/componentes/SelloFuente";
import { conUnidad, nombrePeriodo } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Economía y dinero público" };

export default async function Economia() {
  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde.
      </p>
    );
  }

  const indicadores = await indicadoresDestacados();
  const series = await Promise.all(
    indicadores.map(async (ind) => ({
      indicador: ind,
      datos: await serieHistorica(ind.clave, 40),
    })),
  );

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Economía y dinero público
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Indicadores económicos oficiales con su evolución. Cada serie indica
          su fuente y el periodo exacto al que corresponde.
        </p>
      </header>

      <div className="mb-6 rounded-xl border border-pizarra-200 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Cómo leer estas cifras
        </h2>
        <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-pizarra-700">
          <li>
            · Los organismos estadísticos <strong>revisan</strong> sus cifras.
            Cuando una cambia, se guarda la nueva y se conserva la anterior.
          </li>
          <li>
            · Un dato marcado como <em>provisional</em> puede variar en
            publicaciones posteriores.
          </li>
          <li>
            · El periodo indicado es el que declara el organismo, no la fecha en
            que se publicó el dato.
          </li>
        </ul>
      </div>

      {series.length === 0 ? (
        <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
          Todavía no se han recopilado indicadores.
        </p>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          {series.map(({ indicador, datos }) => (
            <section
              key={indicador.clave}
              className="rounded-xl border border-pizarra-200 bg-white p-5"
            >
              <h2 className="text-sm font-semibold text-pizarra-900">
                {indicador.nombre}
              </h2>
              <p className="mt-1 flex flex-wrap items-baseline gap-2">
                <span className="text-3xl font-bold tracking-tight text-marino-900">
                  {conUnidad(indicador.valor, indicador.unidad)}
                </span>
                <span className="text-sm text-pizarra-500">
                  {nombrePeriodo(indicador.periodo, indicador.periodicidad)}
                </span>
              </p>

              <div className="mt-4">
                <GraficoLinea
                  datos={datos}
                  unidad={indicador.unidad}
                  periodicidad={indicador.periodicidad}
                  titulo={indicador.nombre}
                />
              </div>

              <p className="mt-3 text-xs text-pizarra-500">
                {datos.length} periodos ·{" "}
                {indicador.periodicidad ?? "periodicidad no declarada"}
              </p>

              <div className="mt-3 border-t border-pizarra-100 pt-3">
                <SelloFuente
                  compacto
                  fuente={indicador.fuente_nombre}
                  urlOriginal={indicador.url_original}
                />
              </div>
            </section>
          ))}
        </div>
      )}

      <section className="mt-8 rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-6">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Lo que todavía no está
        </h2>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-700">
          Presupuestos, ejecución presupuestaria, deuda, contratos públicos y
          subvenciones. Están planificados, pero las fuentes correspondientes
          aún no se han verificado como accesibles. Se añadirán cuando lo estén,
          no antes.
        </p>
      </section>
    </div>
  );
}
