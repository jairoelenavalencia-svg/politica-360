import type { Metadata } from "next";
import Link from "next/link";
import {
  resumenCamaras,
  gruposDeCamara,
  representantes,
  type Camara,
} from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { fechaCorta, hace, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Congreso y Senado" };

const NOMBRES: Record<Camara, string> = {
  congreso: "Congreso de los Diputados",
  senado: "Senado",
};

export default async function CamarasPage({
  searchParams,
}: {
  searchParams: Promise<{ camara?: string; q?: string }>;
}) {
  const parametros = await searchParams;
  const camara: Camara = parametros.camara === "congreso" ? "congreso" : "senado";
  const busqueda = (parametros.q ?? "").trim();

  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde.
      </p>
    );
  }

  const [resumen, grupos, lista] = await Promise.all([
    resumenCamaras(),
    gruposDeCamara(camara),
    representantes(camara, busqueda),
  ]);

  const estaCamara = resumen.find((r) => r.camara === camara);
  const otra: Camara = camara === "senado" ? "congreso" : "senado";
  const resumenOtra = resumen.find((r) => r.camara === otra);

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Congreso y Senado
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Composición de las dos cámaras a partir de los datos que publica cada
          una.
        </p>
      </header>

      {/* Selector de cámara */}
      <div
        role="tablist"
        aria-label="Elegir cámara"
        className="mb-6 flex gap-2"
      >
        {(["senado", "congreso"] as Camara[]).map((c) => {
          const activa = c === camara;
          const datos = resumen.find((r) => r.camara === c);
          return (
            <Link
              key={c}
              href={`/congreso?camara=${c}`}
              role="tab"
              aria-selected={activa}
              className={`rounded-xl border px-4 py-2.5 text-sm font-medium transition-colors ${
                activa
                  ? "border-marino-900 bg-marino-900 text-white"
                  : "border-pizarra-200 bg-white text-pizarra-700 hover:border-marino-600"
              }`}
            >
              {NOMBRES[c]}
              <span
                className={`ml-2 text-xs ${
                  activa ? "text-white/70" : "text-pizarra-500"
                }`}
              >
                {datos ? numero(datos.n_representantes) : "sin datos"}
              </span>
            </Link>
          );
        })}
      </div>

      {!estaCamara ? (
        <SinDatos camara={camara} otra={otra} hayOtra={Boolean(resumenOtra)} />
      ) : (
        <>
          <section className="mb-6 grid gap-4 sm:grid-cols-3">
            <Dato
              etiqueta="Representantes"
              valor={numero(estaCamara.n_representantes)}
            />
            <Dato
              etiqueta="Grupos parlamentarios"
              valor={numero(estaCamara.n_grupos)}
            />
            <Dato
              etiqueta="Última consulta"
              valor={hace(estaCamara.ultima_consulta)}
              destacado
            />
          </section>

          {grupos.length > 0 && (
            <section className="mb-8">
              <h2 className="mb-3 text-lg font-bold tracking-tight text-pizarra-900">
                Grupos parlamentarios
              </h2>
              <ul className="grid gap-3 sm:grid-cols-2">
                {grupos.map((g) => (
                  <li
                    key={g.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-pizarra-200 bg-white px-4 py-3"
                  >
                    <span className="text-sm font-medium text-pizarra-900">
                      {g.nombre}
                    </span>
                    <span className="shrink-0 rounded-full bg-marino-900/5 px-2.5 py-1 text-xs font-semibold text-marino-800 tabular-nums">
                      {numero(g.n_miembros)}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-pizarra-500">
                El número es el de representantes que la propia cámara asigna a
                cada grupo. No se ordenan por ideología ni por ninguna
                valoración: solo por tamaño.
              </p>
            </section>
          )}

          <section>
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
              <h2 className="text-lg font-bold tracking-tight text-pizarra-900">
                Representantes
              </h2>
              <form method="GET" className="flex gap-2">
                <input type="hidden" name="camara" value={camara} />
                <label htmlFor="buscar-rep" className="sr-only">
                  Buscar por nombre, grupo o circunscripción
                </label>
                <input
                  id="buscar-rep"
                  name="q"
                  defaultValue={busqueda}
                  placeholder="Nombre, grupo o provincia…"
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
                ? `${numero(lista.length)} resultados para «${busqueda}»`
                : `${numero(lista.length)} representantes`}
            </p>

            {lista.length === 0 ? (
              <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
                Ningún representante coincide con la búsqueda.
              </p>
            ) : (
              <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
                {lista.map((r) => (
                  <li
                    key={`${r.id}-${r.denominacion}`}
                    className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-5 py-3"
                  >
                    <span className="text-sm font-medium text-pizarra-900">
                      {r.nombre_completo}
                    </span>
                    {r.grupo && (
                      <span className="rounded bg-marino-900/5 px-1.5 py-0.5 text-xs text-marino-800">
                        {r.grupo}
                      </span>
                    )}
                    {r.circunscripcion && (
                      <span className="text-xs text-pizarra-500">
                        {r.circunscripcion}
                      </span>
                    )}
                    {r.fecha_alta && (
                      <span className="ml-auto text-xs text-pizarra-500 tabular-nums">
                        desde {fechaCorta(r.fecha_alta)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}

            {estaCamara.fuente_nombre && (
              <p className="mt-3 flex flex-wrap items-center gap-x-2 text-xs text-pizarra-500">
                <span
                  aria-hidden="true"
                  className="inline-block h-2 w-2 rounded-full bg-ambar-500"
                />
                <span className="font-medium text-pizarra-700">
                  {estaCamara.fuente_nombre}
                </span>
                <span>· consultado {hace(estaCamara.ultima_consulta)}</span>
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function Dato({
  etiqueta,
  valor,
  destacado = false,
}: {
  etiqueta: string;
  valor: string;
  destacado?: boolean;
}) {
  return (
    <div className="rounded-xl border border-pizarra-200 bg-white p-4">
      <p className="text-xs tracking-wide text-pizarra-500 uppercase">
        {etiqueta}
      </p>
      <p
        className={`mt-1 text-2xl font-bold tracking-tight ${
          destacado ? "text-ambar-900" : "text-marino-900"
        }`}
      >
        {valor}
      </p>
    </div>
  );
}

/** Explica por qué una cámara está vacía, en vez de dejar un hueco. */
function SinDatos({
  camara,
  otra,
  hayOtra,
}: {
  camara: Camara;
  otra: Camara;
  hayOtra: boolean;
}) {
  return (
    <div className="rounded-xl border border-pizarra-200 bg-white px-6 py-8">
      <h2 className="text-base font-semibold text-pizarra-900">
        Todavía no hay datos del {NOMBRES[camara]}
      </h2>
      {camara === "congreso" ? (
        <div className="mt-2 space-y-2 text-sm leading-relaxed text-pizarra-700">
          <p>
            El Congreso publica sus datos abiertos y su <code>robots.txt</code>{" "}
            no restringe el acceso automatizado. Sin embargo, su servidor
            rechaza las peticiones de este programa con un error de acceso
            denegado.
          </p>
          <p>
            <strong>No se intenta esquivar ese bloqueo.</strong> Falsificar la
            identidad del programa para sortear el control de un organismo
            público sería incompatible con lo que esta plataforma dice ser.
          </p>
          <p className="text-pizarra-500">
            La vía que queda es pedir acceso al propio Congreso para
            reutilización de datos.
          </p>
        </div>
      ) : (
        <p className="mt-2 text-sm leading-relaxed text-pizarra-700">
          Ejecuta la recopilación del Senado para traerlos.
        </p>
      )}
      {hayOtra && (
        <p className="mt-4">
          <Link
            href={`/congreso?camara=${otra}`}
            className="text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
          >
            Ver {NOMBRES[otra]} →
          </Link>
        </p>
      )}
    </div>
  );
}
