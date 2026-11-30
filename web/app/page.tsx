import Link from "next/link";
import {
  indicadoresDestacados,
  ultimasDisposiciones,
  estadoFuentes,
  resumenGeneral,
  volumenFuente,
} from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import SelloFuente from "@/componentes/SelloFuente";
import { conUnidad, fechaCorta, hace, nombrePeriodo, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";

export default async function Portada() {
  if (!(await bdDisponible())) return <SinBaseDeDatos />;

  const [indicadores, disposiciones, fuentes, resumen] = await Promise.all([
    indicadoresDestacados(),
    ultimasDisposiciones(8),
    estadoFuentes(),
    resumenGeneral(),
  ]);

  return (
    <div className="space-y-10">
      {/* Presentación */}
      <section className="overflow-hidden rounded-2xl bg-marino-900 px-6 py-10 lg:px-10 lg:py-12">
        <h1 className="text-3xl font-bold tracking-tight text-white lg:text-4xl">
          Política <span className="text-ambar-500">360</span>
        </h1>
        <p className="mt-3 max-w-2xl text-lg text-white/85">
          Información oficial sobre la política española, con el enlace al
          documento original y la fecha de actualización en cada dato.
        </p>
        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-white/60">
          Plataforma independiente. No pertenece a ningún partido, gobierno ni
          institución, y aplica los mismos criterios a todos ellos.
        </p>

        <dl className="mt-8 flex flex-wrap gap-x-10 gap-y-4">
          <div>
            <dt className="text-xs tracking-wide text-white/50 uppercase">
              Documentos oficiales
            </dt>
            <dd className="text-2xl font-semibold text-white">
              {numero(resumen?.n_documentos ?? 0)}
            </dd>
          </div>
          <div>
            <dt className="text-xs tracking-wide text-white/50 uppercase">
              Datos estadísticos
            </dt>
            <dd className="text-2xl font-semibold text-white">
              {numero(resumen?.n_valores ?? 0)}
            </dd>
          </div>
          <div>
            <dt className="text-xs tracking-wide text-white/50 uppercase">
              Última actualización
            </dt>
            <dd className="text-2xl font-semibold text-ambar-500">
              {hace(resumen?.ultima_actualizacion)}
            </dd>
          </div>
        </dl>
      </section>

      {/* Indicadores */}
      <section aria-labelledby="titulo-datos">
        <div className="mb-4 flex items-baseline justify-between gap-4">
          <h2
            id="titulo-datos"
            className="text-xl font-bold tracking-tight text-pizarra-900"
          >
            Datos clave de España
          </h2>
          <Link
            href="/economia"
            className="text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
          >
            Ver evolución →
          </Link>
        </div>

        {indicadores.length === 0 ? (
          <AvisoVacio texto="Todavía no se han recopilado indicadores económicos." />
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {indicadores.map((ind) => (
              <li
                key={ind.clave}
                className="flex flex-col rounded-xl border border-pizarra-200 bg-white p-5"
              >
                {/* Altura mínima fija en el título: así las cifras de todas
                    las tarjetas quedan a la misma altura aunque un nombre
                    ocupe dos líneas. */}
                <p className="min-h-10 text-sm leading-snug font-medium text-pizarra-700">
                  {ind.nombre}
                </p>
                <p className="mt-2 text-3xl font-bold tracking-tight text-marino-900">
                  {conUnidad(ind.valor, ind.unidad)}
                </p>
                <p className="mt-1 text-sm text-pizarra-500">
                  {nombrePeriodo(ind.periodo, ind.periodicidad)}
                  {ind.es_provisional && (
                    <span className="ml-1.5 rounded bg-ambar-100 px-1.5 py-0.5 text-xs font-medium text-ambar-900">
                      provisional
                    </span>
                  )}
                </p>
                <div className="mt-auto border-t border-pizarra-100 pt-3">
                  <SelloFuente
                    compacto
                    fuente={ind.fuente_nombre}
                    urlOriginal={ind.url_original}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Últimas disposiciones */}
      <section aria-labelledby="titulo-ultimas">
        <div className="mb-4 flex items-baseline justify-between gap-4">
          <h2
            id="titulo-ultimas"
            className="text-xl font-bold tracking-tight text-pizarra-900"
          >
            Últimas disposiciones publicadas
          </h2>
          <Link
            href="/buscador"
            className="text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
          >
            Buscar en todas →
          </Link>
        </div>

        {disposiciones.length === 0 ? (
          <AvisoVacio texto="Todavía no se han recopilado disposiciones. Ejecuta el conector del BOE." />
        ) : (
          <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
            {disposiciones.map((d) => (
              <li key={d.id}>
                <Link
                  href={`/documento/${d.id}`}
                  className="flex gap-4 px-5 py-4 transition-colors hover:bg-pizarra-50"
                >
                  <time
                    dateTime={d.fecha_publicacion ?? undefined}
                    className="w-20 shrink-0 pt-0.5 text-xs font-medium text-pizarra-500 tabular-nums"
                  >
                    {fechaCorta(d.fecha_publicacion) ?? "—"}
                  </time>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm leading-snug font-medium text-pizarra-900">
                      {d.titulo ?? d.identificador_oficial}
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-pizarra-500">
                      {d.rango && (
                        <span className="rounded bg-marino-900/5 px-1.5 py-0.5 font-medium text-marino-800">
                          {d.rango}
                        </span>
                      )}
                      <span>{d.identificador_oficial}</span>
                      {d.n_versiones > 1 && (
                        <span className="font-medium text-ambar-900">
                          · {d.n_versiones} versiones
                        </span>
                      )}
                    </p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Estado de las fuentes */}
      <section aria-labelledby="titulo-fuentes">
        <h2
          id="titulo-fuentes"
          className="mb-1 text-xl font-bold tracking-tight text-pizarra-900"
        >
          De dónde sale esta información
        </h2>
        <p className="mb-4 text-sm text-pizarra-500">
          Cuándo se consultó por última vez cada fuente oficial.
        </p>
        <ul className="grid gap-3 sm:grid-cols-2">
          {fuentes.map((f) => (
            <li
              key={f.codigo}
              className="flex items-start gap-3 rounded-xl border border-pizarra-200 bg-white p-4"
            >
              <span
                aria-hidden="true"
                className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${
                  f.ultimo_estado === "ok"
                    ? "bg-verde-600"
                    : f.ultimo_estado === "error"
                      ? "bg-rojo-600"
                      : "bg-ambar-500"
                }`}
              />
              <div className="min-w-0">
                <p className="text-sm font-semibold text-pizarra-900">
                  {f.nombre}
                </p>
                <p className="mt-0.5 text-xs text-pizarra-500">
                  Consultada {hace(f.ultima_consulta_ok)} · {volumenFuente(f)}
                </p>
              </div>
            </li>
          ))}
        </ul>
        <p className="mt-4">
          <Link
            href="/fuentes"
            className="text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
          >
            Ver condiciones de uso de cada fuente →
          </Link>
        </p>
      </section>
    </div>
  );
}

function AvisoVacio({ texto }: { texto: string }) {
  return (
    <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
      {texto}
    </p>
  );
}

function SinBaseDeDatos() {
  return (
    <div className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-6 py-8">
      <h1 className="text-lg font-bold text-rojo-600">
        No se puede conectar con la base de datos
      </h1>
      <p className="mt-2 max-w-xl text-sm leading-relaxed text-pizarra-700">
        La web no muestra información inventada cuando la base de datos no
        responde: prefiere avisar. Comprueba que PostgreSQL está en marcha y que
        el esquema está aplicado.
      </p>
      <pre className="mt-4 overflow-x-auto rounded-lg bg-white px-4 py-3 text-xs text-pizarra-700">
        sudo service postgresql start
      </pre>
    </div>
  );
}
