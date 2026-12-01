import type { Metadata } from "next";
import { organismos, designaciones } from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { fechaCorta, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Gobierno y administraciones" };

export default async function Gobierno() {
  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde.
      </p>
    );
  }

  const [lista, cargos] = await Promise.all([organismos(), designaciones()]);

  const nombramientos = cargos.filter((c) => c.fecha_alta && !c.fecha_baja);
  const ceses = cargos.filter((c) => c.fecha_baja);

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Gobierno y administraciones
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Qué organismos publican normativa y qué altos cargos se nombran o
          cesan, a partir de lo publicado en el Boletín Oficial del Estado.
        </p>
      </header>

      {/* Advertencia metodológica, antes de los datos */}
      <div className="mb-6 rounded-xl border border-marino-900/15 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Cómo se ha obtenido esto
        </h2>
        <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-pizarra-700">
          <li>
            · Los nombramientos y ceses se extraen del <strong>título</strong>{" "}
            de los Reales Decretos publicados en el BOE. Cada uno enlaza con
            su disposición original, que es la que da fe.
          </li>
          <li>
            · Cuando el título no encaja con claridad,{" "}
            <strong>no se extrae nada</strong>. Es preferible que falte un
            cargo a atribuírselo a quien no le corresponde.
          </li>
          <li>
            · La lista de organismos es <em>quién firma lo que se publica</em>,
            no el organigrama oficial de la Administración. No son lo mismo.
          </li>
          <li>
            · Un cese sin fecha de nombramiento significa que esa persona fue
            cesada pero su nombramiento no está entre lo recopilado, no que
            no existiera.
          </li>
        </ul>
      </div>

      {/* Altos cargos */}
      <section className="mb-10">
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Altos cargos
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          {numero(nombramientos.length)}{" "}
          {nombramientos.length === 1 ? "nombramiento" : "nombramientos"} y{" "}
          {numero(ceses.length)} {ceses.length === 1 ? "cese" : "ceses"} entre
          los documentos recopilados.
        </p>

        {cargos.length === 0 ? (
          <div className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8">
            <p className="text-center text-sm text-pizarra-500">
              Todavía no se han extraído nombramientos.
            </p>
            <pre className="mt-3 overflow-x-auto rounded-lg bg-pizarra-50 px-4 py-2 text-center text-xs text-pizarra-700">
              python -m politica360.cli gobierno
            </pre>
          </div>
        ) : (
          <ul className="space-y-3">
            {cargos.map((c) => {
              const esCese = Boolean(c.fecha_baja);
              return (
                <li
                  key={c.id}
                  className="rounded-xl border border-pizarra-200 bg-white p-5"
                >
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span
                      className={`rounded px-2 py-0.5 text-xs font-semibold ${
                        esCese
                          ? "bg-pizarra-100 text-pizarra-700"
                          : "bg-verde-100 text-verde-600"
                      }`}
                    >
                      {esCese ? "Cese" : "Nombramiento"}
                    </span>
                    <span className="text-base font-semibold text-pizarra-900">
                      {c.nombre_completo}
                    </span>
                    <span className="text-xs text-pizarra-500 tabular-nums">
                      {fechaCorta(c.fecha_baja ?? c.fecha_alta)}
                    </span>
                  </div>

                  <p className="mt-1.5 text-sm text-pizarra-700">
                    {c.denominacion}
                  </p>

                  {/* El título oficial, siempre a la vista junto al extracto */}
                  {c.titulo && (
                    <details className="mt-3 text-xs">
                      <summary className="cursor-pointer text-marino-700 hover:underline">
                        Ver el texto oficial del que sale este dato
                      </summary>
                      <p className="mt-2 rounded-lg bg-pizarra-50 px-3 py-2 leading-relaxed text-pizarra-700">
                        {c.titulo}
                      </p>
                    </details>
                  )}

                  <p className="mt-2.5 flex flex-wrap items-center gap-x-2 text-xs text-pizarra-500">
                    <span
                      aria-hidden="true"
                      className="inline-block h-2 w-2 rounded-full bg-ambar-500"
                    />
                    <span className="font-medium text-pizarra-700">
                      {c.fuente_nombre}
                    </span>
                    {c.identificador && <span>· {c.identificador}</span>}
                    {c.url_original && (
                      <a
                        href={c.url_original}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline underline-offset-2 hover:text-marino-700"
                      >
                        Ver original ↗
                      </a>
                    )}
                  </p>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* Organismos */}
      <section>
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Organismos que publican normativa
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Ordenados por número de disposiciones publicadas entre las
          recopiladas.
        </p>

        {lista.length === 0 ? (
          <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
            Todavía no hay disposiciones recopiladas.
          </p>
        ) : (
          <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
            {lista.map((o) => (
              <li
                key={o.departamento}
                className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-5 py-3"
              >
                <span className="min-w-0 flex-1 text-sm font-medium text-pizarra-900">
                  {o.departamento}
                </span>
                {o.rangos && (
                  <span className="text-xs text-pizarra-500">{o.rangos}</span>
                )}
                {o.ultima && (
                  <span className="text-xs text-pizarra-500 tabular-nums">
                    {fechaCorta(o.ultima)}
                  </span>
                )}
                <span className="shrink-0 rounded-full bg-marino-900/5 px-2.5 py-1 text-xs font-semibold text-marino-800 tabular-nums">
                  {numero(o.n_disposiciones)}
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
          El organigrama completo de la Administración, las comunidades
          autónomas y las administraciones locales. Existe un directorio
          oficial de unidades orgánicas que podría cubrirlo, pero todavía no
          se ha verificado que sea accesible, y hasta entonces no se añade.
        </p>
      </section>
    </div>
  );
}
