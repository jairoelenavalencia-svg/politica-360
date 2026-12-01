import type { Metadata } from "next";
import Link from "next/link";
import { partidos, todosLosGrupos, todasLasPersonas } from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { numero } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Partidos y representantes" };

export default async function Partidos({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  const busqueda = (q ?? "").trim();

  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde.
      </p>
    );
  }

  const [listaPartidos, grupos, personas] = await Promise.all([
    partidos(),
    todosLosGrupos(),
    todasLasPersonas(busqueda),
  ]);

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Partidos y representantes
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Quién ocupa cada cargo público, según los registros oficiales.
        </p>
      </header>

      {/* La distinción que más se confunde, antes que nada */}
      <div className="mb-8 rounded-xl border border-marino-900/15 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Un grupo parlamentario no es un partido
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-pizarra-700">
          Son cosas distintas y aquí se mantienen separadas. Un mismo grupo
          puede reunir a varios partidos: el Grupo Plural del Senado agrupa a
          Junts, Coalición Canaria, la Agrupación Herreña Independiente y el
          Bloque Nacionalista Galego. Tratarlos como lo mismo daría una
          imagen falsa de a quién representa cada cual.
        </p>
      </div>

      {/* Grupos parlamentarios */}
      <section className="mb-10">
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Grupos parlamentarios
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Ordenados por número de miembros. Sin criterios ideológicos.
        </p>

        {grupos.length === 0 ? (
          <Vacio texto="Todavía no se han recopilado grupos parlamentarios." />
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {grupos.map((g) => (
              <li
                key={g.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-pizarra-200 bg-white px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-pizarra-900">
                    {g.nombre}
                  </p>
                  <p className="mt-0.5 text-xs text-pizarra-500 capitalize">
                    {g.camara}
                  </p>
                </div>
                <span className="shrink-0 rounded-full bg-marino-900/5 px-2.5 py-1 text-xs font-semibold text-marino-800 tabular-nums">
                  {numero(g.n_miembros)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Partidos */}
      <section className="mb-10">
        <h2 className="mb-1 text-lg font-bold tracking-tight text-pizarra-900">
          Partidos
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Formaciones políticas registradas como tales en las fuentes
          oficiales.
        </p>

        {listaPartidos.length === 0 ? (
          <div className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-6">
            <p className="text-sm leading-relaxed text-pizarra-700">
              Todavía no hay partidos registrados. Las fuentes recopiladas
              publican los <strong>grupos parlamentarios</strong>, que son los
              de arriba, pero no siempre identifican por separado los partidos
              que los componen.
            </p>
            <p className="mt-2 text-sm text-pizarra-500">
              No se deducen a partir del nombre de los grupos: eso sería
              inventarse una correspondencia que la fuente no establece.
            </p>
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {listaPartidos.map((p) => (
              <li
                key={p.id}
                className="rounded-xl border border-pizarra-200 bg-white px-4 py-3"
              >
                <p className="text-sm font-medium text-pizarra-900">
                  {p.nombre}
                </p>
                {p.siglas && p.siglas !== p.nombre && (
                  <p className="mt-0.5 text-xs text-pizarra-500">{p.siglas}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Representantes */}
      <section>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-lg font-bold tracking-tight text-pizarra-900">
            Representantes y altos cargos
          </h2>
          <form method="GET" className="flex gap-2">
            <label htmlFor="buscar-persona" className="sr-only">
              Buscar por nombre
            </label>
            <input
              id="buscar-persona"
              name="q"
              defaultValue={busqueda}
              placeholder="Buscar por nombre…"
              className="rounded-lg border border-pizarra-200 bg-white px-3 py-1.5 text-sm focus:border-marino-600 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-marino-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-marino-800"
            >
              Buscar
            </button>
          </form>
        </div>

        <p className="mb-3 text-sm text-pizarra-500">
          {busqueda
            ? `${numero(personas.length)} resultados para «${busqueda}»`
            : `${numero(personas.length)} personas con cargo documentado`}
        </p>

        {personas.length === 0 ? (
          <Vacio
            texto={
              busqueda
                ? "Nadie coincide con esa búsqueda."
                : "Todavía no hay representantes recopilados."
            }
          />
        ) : (
          <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
            {personas.map((p) => (
              <li key={p.id}>
                <Link
                  href={`/representante/${p.id}`}
                  className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-5 py-3 transition-colors hover:bg-pizarra-50"
                >
                  <span className="text-sm font-medium text-pizarra-900">
                    {p.nombre_completo}
                  </span>
                  {p.ultimo_cargo && (
                    <span className="min-w-0 flex-1 truncate text-xs text-pizarra-500">
                      {p.ultimo_cargo}
                    </span>
                  )}
                  <span className="text-xs text-pizarra-500">
                    {p.fuente_nombre}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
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
