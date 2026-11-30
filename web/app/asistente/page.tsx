import type { Metadata } from "next";
import { comprobarSalud, preguntarAsistente } from "@/lib/api";
import { fechaCorta } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Asistente político" };

const EJEMPLOS = [
  "Qué regula el Real Decreto sobre la Comisión Asesora de Libertad Religiosa",
  "Qué normas se han publicado sobre formación profesional",
  "Qué dice el BOE sobre subvenciones a la vivienda",
];

export default async function Asistente({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  const pregunta = (q ?? "").trim();
  const salud = await comprobarSalud();
  const respuesta = pregunta ? await preguntarAsistente(pregunta) : null;

  return (
    <div className="mx-auto max-w-3xl">
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Asistente político
        </h1>
        <p className="mt-1.5 text-sm leading-relaxed text-pizarra-500">
          Pregunta sobre la documentación oficial recopilada. Las respuestas se
          construyen solo a partir de esos documentos, y siempre se citan.
        </p>
      </header>

      <div className="mb-6 rounded-xl border border-marino-900/15 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Cómo funciona, y qué no hace
        </h2>
        <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-pizarra-700">
          <li>
            · Busca primero en los documentos oficiales y responde solo con lo
            que encuentra. No usa conocimiento propio sobre política española.
          </li>
          <li>
            · Si no encuentra documentación suficiente, lo dice en lugar de
            improvisar.
          </li>
          <li>
            · Antes de mostrar una respuesta se comprueba que{" "}
            <strong>todas sus cifras aparecen en los documentos</strong>. Si
            alguna no aparece, la respuesta se bloquea.
          </li>
          <li>· No opina sobre partidos ni valora si una norma es buena o mala.</li>
        </ul>
      </div>

      <form method="GET" className="mb-6">
        <label
          htmlFor="pregunta"
          className="mb-1.5 block text-sm font-medium text-pizarra-900"
        >
          Tu pregunta
        </label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            id="pregunta"
            name="q"
            defaultValue={pregunta}
            placeholder="Por ejemplo: qué normas se han publicado sobre vivienda"
            maxLength={500}
            className="flex-1 rounded-xl border border-pizarra-200 bg-white px-4 py-2.5 text-sm text-pizarra-900 placeholder:text-pizarra-500 focus:border-marino-600 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-xl bg-marino-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-marino-800"
          >
            Preguntar
          </button>
        </div>
        <p className="mt-1.5 text-xs text-pizarra-500">
          La respuesta puede tardar entre 20 segundos y un par de minutos: el
          modelo funciona en tu propio ordenador, sin enviar nada a internet.
        </p>
      </form>

      {!pregunta && (
        <div className="rounded-xl border border-pizarra-200 bg-white px-5 py-6">
          <p className="text-sm text-pizarra-500">Puedes probar con:</p>
          <ul className="mt-2 space-y-1.5">
            {EJEMPLOS.map((e) => (
              <li key={e}>
                <a
                  href={`/asistente?q=${encodeURIComponent(e)}`}
                  className="text-sm text-marino-700 underline underline-offset-2 hover:text-marino-900"
                >
                  {e}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!salud.disponible && <Aviso tipo="error" titulo="El asistente no está disponible" texto={salud.motivo} />}

      {salud.disponible && !salud.datos.ollama && (
        <Aviso
          tipo="aviso"
          titulo="El modelo de lenguaje no está instalado"
          texto={
            "Para que el asistente redacte respuestas hace falta Ollama, que " +
            "funciona en tu ordenador y es gratuito. Sin él, al preguntar se " +
            "mostrarán igualmente los documentos oficiales relacionados."
          }
        />
      )}

      {respuesta && !respuesta.disponible && (
        <Aviso tipo="error" titulo="No se pudo responder" texto={respuesta.motivo} />
      )}

      {respuesta?.disponible && (() => {
        const r = respuesta.datos;
        const bloqueada = r.estado === "bloqueada";
        return (
          <section aria-live="polite">
            <div
              className={`rounded-xl border px-5 py-4 ${
                bloqueada
                  ? "border-rojo-600/40 bg-rojo-100"
                  : r.estado === "respondida"
                    ? "border-pizarra-200 bg-white"
                    : "border-pizarra-200 bg-pizarra-100"
              }`}
            >
              <p className="text-xs tracking-wide text-pizarra-500 uppercase">
                Pregunta
              </p>
              <p className="mt-1 mb-3 text-sm text-pizarra-900">«{pregunta}»</p>
              {r.texto.split("\n\n").map((parrafo, i) => (
                <p key={i} className="mt-2 text-sm leading-relaxed text-pizarra-700">
                  {parrafo}
                </p>
              ))}
              {bloqueada && r.cifras_sin_respaldo.length > 0 && (
                <p className="mt-3 rounded-lg bg-white px-3 py-2 text-xs text-rojo-600">
                  Cifras que no aparecen en los documentos:{" "}
                  <strong>{r.cifras_sin_respaldo.join(", ")}</strong>
                </p>
              )}
            </div>

            {r.estado === "respondida" && (
              <p className="mt-2 text-xs text-pizarra-500">
                Respuesta generada automáticamente a partir de los documentos
                citados. No es un texto oficial: consulta siempre el original.
              </p>
            )}

            {r.documentos.length > 0 && (
              <section className="mt-6">
                <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
                  Documentos utilizados ({r.documentos.length})
                </h2>
                <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white">
                  {r.documentos.map((d) => (
                    <li key={d.identificador} className="px-5 py-3">
                      <p className="text-sm font-medium text-pizarra-900">
                        {d.titulo ?? d.identificador}
                      </p>
                      <p className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-pizarra-500">
                        <span className="inline-flex items-center gap-1.5">
                          <span
                            aria-hidden="true"
                            className="inline-block h-2 w-2 rounded-full bg-ambar-500"
                          />
                          {d.fuente}
                        </span>
                        <span>· {d.identificador}</span>
                        {d.fecha && <span>· {fechaCorta(d.fecha)}</span>}
                        <a
                          href={d.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="underline underline-offset-2 hover:text-marino-700"
                        >
                          Ver original ↗
                        </a>
                      </p>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {r.avisos.length > 0 && (
              <ul className="mt-4 space-y-1">
                {r.avisos.map((a, i) => (
                  <li key={i} className="text-xs text-pizarra-500">
                    · {a.slice(0, 220)}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })()}
    </div>
  );
}

function Aviso({
  tipo,
  titulo,
  texto,
}: {
  tipo: "error" | "aviso";
  titulo: string;
  texto: string;
}) {
  const estilo =
    tipo === "error"
      ? "border-rojo-600/30 bg-rojo-100 text-rojo-600"
      : "border-ambar-500/40 bg-ambar-100/50 text-ambar-900";
  return (
    <div className={`mb-6 rounded-xl border px-5 py-4 ${estilo}`}>
      <p className="text-sm font-semibold">{titulo}</p>
      <p className="mt-1 text-sm leading-relaxed text-pizarra-700">{texto}</p>
    </div>
  );
}
