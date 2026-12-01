import type { Metadata } from "next";
import { comprobarSalud, verificarAfirmacion } from "@/lib/api";
import { fechaCorta } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Verificador de información" };

/** Colores por veredicto. Ninguno es rojo de "mentira": el rojo se reserva
 *  para "contradicha por la documentación", que no es lo mismo. */
const ESTILOS: Record<string, { fondo: string; borde: string; texto: string }> = {
  confirmada: { fondo: "bg-verde-100", borde: "border-verde-600/40", texto: "text-verde-600" },
  contradicha: { fondo: "bg-rojo-100", borde: "border-rojo-600/40", texto: "text-rojo-600" },
  parcialmente_respaldada: { fondo: "bg-ambar-100", borde: "border-ambar-500/50", texto: "text-ambar-900" },
  contexto_insuficiente: { fondo: "bg-pizarra-100", borde: "border-pizarra-200", texto: "text-pizarra-700" },
  sin_evidencia: { fondo: "bg-pizarra-100", borde: "border-pizarra-200", texto: "text-pizarra-700" },
};

const EJEMPLOS = [
  "La tasa de paro es del 10%",
  "El paro en Andalucía es del 25%",
  "La inflación es del 4,1%",
  "Se ha aprobado un plan estatal de vivienda",
];

export default async function Verificador({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  const afirmacion = (q ?? "").trim();
  const salud = await comprobarSalud();
  const resultado = afirmacion ? await verificarAfirmacion(afirmacion) : null;

  return (
    <div className="mx-auto max-w-3xl">
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Verificador de información
        </h1>
        <p className="mt-1.5 text-sm leading-relaxed text-pizarra-500">
          Escribe una afirmación y comprueba qué dicen sobre ella los documentos
          oficiales recopilados.
        </p>
      </header>

      {/* Lo primero que se lee, antes incluso del buscador. */}
      <div className="mb-6 rounded-xl border border-marino-900/15 bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-pizarra-900">
          Esto no dice si algo es verdad o mentira
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-pizarra-700">
          Responde a una pregunta más concreta: <em>¿qué dicen los documentos
          oficiales que tenemos sobre esto?</em> No emite juicios ni valora
          intenciones. Y si no encuentra documentación, dirá que no hay
          evidencia suficiente, <strong>nunca que la afirmación sea falsa</strong>:
          son cosas distintas.
        </p>
        <p className="mt-2 text-sm leading-relaxed text-pizarra-700">
          Cuando la afirmación da una <strong>cifra sobre un indicador
          medido</strong> (el paro, la inflación, el PIB, la población), se
          compara directamente con el dato oficial. Esa comprobación es
          aritmética: no interviene ninguna inteligencia artificial y da
          siempre el mismo resultado.
        </p>
      </div>

      <form method="GET" className="mb-6">
        <label
          htmlFor="afirmacion"
          className="mb-1.5 block text-sm font-medium text-pizarra-900"
        >
          Afirmación que quieres comprobar
        </label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            id="afirmacion"
            name="q"
            defaultValue={afirmacion}
            placeholder="Por ejemplo: se ha aprobado una nueva ley de vivienda"
            maxLength={500}
            className="flex-1 rounded-xl border border-pizarra-200 bg-white px-4 py-2.5 text-sm text-pizarra-900 placeholder:text-pizarra-500 focus:border-marino-600 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-xl bg-marino-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-marino-800"
          >
            Comprobar
          </button>
        </div>
      </form>

      {!afirmacion && (
        <div className="rounded-xl border border-pizarra-200 bg-white px-5 py-6">
          <p className="text-sm text-pizarra-500">Puedes probar con:</p>
          <ul className="mt-2 space-y-1.5">
            {EJEMPLOS.map((e) => (
              <li key={e}>
                <a
                  href={`/verificador?q=${encodeURIComponent(e)}`}
                  className="text-sm text-marino-700 underline underline-offset-2 hover:text-marino-900"
                >
                  {e}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!salud.disponible && (
        <ServicioCaido motivo={salud.motivo} />
      )}

      {salud.disponible && !salud.datos.ollama && (
        <div className="mb-6 rounded-xl border border-ambar-500/40 bg-ambar-100/50 px-5 py-4">
          <p className="text-sm font-semibold text-ambar-900">
            Funcionando con capacidades reducidas
          </p>
          <p className="mt-1 text-sm leading-relaxed text-pizarra-700">
            El modelo de lenguaje local (Ollama) no está disponible, así que no
            se puede analizar qué postura tiene cada documento. Lo que sí
            funciona es la búsqueda: se mostrarán los documentos oficiales
            relacionados para que los leas tú.
          </p>
        </div>
      )}

      {/* Si el servicio entero está caído ya se ha avisado arriba: repetir
          el mismo mensaje dos veces solo confunde. */}
      {salud.disponible && resultado && !resultado.disponible && (
        <ServicioCaido motivo={resultado.motivo} />
      )}

      {resultado?.disponible && (() => {
        const r = resultado.datos;
        const estilo = ESTILOS[r.veredicto] ?? ESTILOS.contexto_insuficiente;
        const apoyos = r.evaluaciones.filter((e) => e.postura === "apoya");
        const contras = r.evaluaciones.filter((e) => e.postura === "contradice");

        return (
          <section aria-live="polite">
            <div className={`rounded-xl border ${estilo.borde} ${estilo.fondo} px-5 py-4`}>
              <p className="text-xs tracking-wide text-pizarra-500 uppercase">
                Afirmación comprobada
              </p>
              <p className="mt-1 text-sm text-pizarra-900">«{r.afirmacion}»</p>
              <p className={`mt-3 text-lg font-bold ${estilo.texto}`}>
                {r.etiqueta}
              </p>
              {r.explicacion.split("\n\n").map((parrafo, i) => (
                <p key={i} className="mt-2 text-sm leading-relaxed text-pizarra-700">
                  {parrafo}
                </p>
              ))}
            </div>

            {(apoyos.length > 0 || contras.length > 0) && (
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <ListaPosturas titulo="Lo respaldan" lista={apoyos} color="verde" />
                <ListaPosturas titulo="Dicen lo contrario" lista={contras} color="rojo" />
              </div>
            )}

            {r.documentos.length > 0 && (
              <section className="mt-6">
                <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
                  Documentos consultados ({r.documentos.length})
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

function ListaPosturas({
  titulo,
  lista,
  color,
}: {
  titulo: string;
  lista: { identificador: string; motivo: string; url: string }[];
  color: "verde" | "rojo";
}) {
  if (lista.length === 0) return null;
  const punto = color === "verde" ? "bg-verde-600" : "bg-rojo-600";
  return (
    <div className="rounded-xl border border-pizarra-200 bg-white p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-pizarra-900">
        <span aria-hidden="true" className={`h-2 w-2 rounded-full ${punto}`} />
        {titulo} ({lista.length})
      </h3>
      <ul className="mt-2 space-y-2">
        {lista.map((e) => (
          <li key={e.identificador} className="text-xs text-pizarra-700">
            <a
              href={e.url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-marino-700 underline underline-offset-2"
            >
              {e.identificador}
            </a>
            {e.motivo && <span className="text-pizarra-500"> — {e.motivo}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ServicioCaido({ motivo }: { motivo: string }) {
  return (
    <div className="mb-6 rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4">
      <p className="text-sm font-semibold text-rojo-600">
        El verificador no está disponible
      </p>
      <p className="mt-1 text-sm leading-relaxed text-pizarra-700">{motivo}</p>
      <p className="mt-2 text-sm text-pizarra-700">
        No se muestra ningún resultado provisional: preferimos no decir nada
        antes que dar una valoración que no podemos respaldar.
      </p>
    </div>
  );
}
