import { notFound } from "next/navigation";
import type { Metadata } from "next";
import Link from "next/link";
import { personaPorId, cargosDePersona } from "@/lib/consultas";
import { fechaCorta } from "@/lib/formato";

export const dynamic = "force-dynamic";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const persona = await personaPorId(Number(id));
  return { title: persona?.nombre_completo ?? "Representante" };
}

/** Campos de los metadatos que no aportan nada al lector. */
const OCULTOS = new Set(["biografia", "origen"]);

export default async function FichaRepresentante({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const numeroId = Number(id);
  if (!Number.isInteger(numeroId)) notFound();

  const persona = await personaPorId(numeroId);
  if (!persona) notFound();

  const cargos = await cargosDePersona(numeroId);
  const vigentes = cargos.filter((c) => !c.fecha_baja);
  const pasados = cargos.filter((c) => c.fecha_baja);

  const metadatos = persona.metadatos ?? {};
  const biografia =
    typeof metadatos.biografia === "string" ? metadatos.biografia : null;
  const otros = Object.entries(metadatos).filter(
    ([clave, valor]) =>
      !OCULTOS.has(clave) && typeof valor === "string" && valor.trim(),
  );

  return (
    <article className="mx-auto max-w-3xl">
      <p className="mb-2 text-sm">
        <Link
          href="/partidos"
          className="text-marino-700 underline underline-offset-2 hover:text-marino-900"
        >
          ← Volver a representantes
        </Link>
      </p>

      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          {persona.nombre_completo}
        </h1>
        <p className="mt-1.5 flex flex-wrap items-center gap-x-2 text-sm text-pizarra-500">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 rounded-full bg-ambar-500"
          />
          <span>Datos procedentes de: {persona.fuente_nombre}</span>
          {persona.url_ficha && (
            <a
              href={persona.url_ficha}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-2 hover:text-marino-700"
            >
              Ficha oficial ↗
            </a>
          )}
        </p>
      </header>

      {/* Advertencia de alcance, antes de los datos */}
      <div className="mb-6 rounded-xl border border-marino-900/15 bg-white px-5 py-4 text-sm leading-relaxed text-pizarra-700">
        <p>
          Esta ficha recoge <strong>únicamente la actividad institucional</strong>{" "}
          que consta en fuentes oficiales: cargos, fechas y los documentos que
          los acreditan.
        </p>
        <p className="mt-2">
          No incluye datos personales ajenos al cargo, ni valoraciones, ni
          información sobre procesos judiciales. Tampoco recoge declaraciones:
          solo lo que figura en registros oficiales.
        </p>
      </div>

      {cargos.length === 0 ? (
        <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-8 text-center text-sm text-pizarra-500">
          No consta ningún cargo para esta persona entre los documentos
          recopilados.
        </p>
      ) : (
        <>
          {vigentes.length > 0 && (
            <ListaCargos titulo="Cargos sin fecha de cese" cargos={vigentes} />
          )}
          {pasados.length > 0 && (
            <ListaCargos titulo="Cargos finalizados" cargos={pasados} />
          )}
        </>
      )}

      {biografia && (
        <section className="mt-8">
          <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
            Reseña publicada por la cámara
          </h2>
          <div className="rounded-xl border border-pizarra-200 bg-white px-5 py-4">
            <p className="text-sm leading-relaxed whitespace-pre-wrap text-pizarra-700">
              {biografia}
            </p>
          </div>
          <p className="mt-2 text-xs text-pizarra-500">
            Texto redactado y publicado por la propia institución, reproducido
            sin modificar. No es un texto de Política 360.
          </p>
        </section>
      )}

      {otros.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
            Otros datos publicados por la fuente
          </h2>
          <dl className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white text-sm">
            {otros.map(([clave, valor]) => (
              <div key={clave} className="flex flex-wrap gap-x-3 px-5 py-2.5">
                <dt className="font-medium text-pizarra-700">{clave}</dt>
                <dd className="text-pizarra-900">{String(valor)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-xs text-pizarra-500">
            Campos tal como los publica la fuente, sin renombrar ni
            reinterpretar.
          </p>
        </section>
      )}
    </article>
  );
}

function ListaCargos({
  titulo,
  cargos,
}: {
  titulo: string;
  cargos: Awaited<ReturnType<typeof cargosDePersona>>;
}) {
  return (
    <section className="mb-6">
      <h2 className="mb-3 text-lg font-bold tracking-tight text-pizarra-900">
        {titulo}
      </h2>
      <ul className="space-y-3">
        {cargos.map((c) => (
          <li
            key={c.id}
            className="rounded-xl border border-pizarra-200 bg-white p-5"
          >
            <p className="text-sm font-semibold text-pizarra-900">
              {c.denominacion}
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-pizarra-500">
              {c.camara && (
                <span className="rounded bg-marino-900/5 px-1.5 py-0.5 text-marino-800 capitalize">
                  {c.camara}
                </span>
              )}
              {c.grupo && <span>{c.grupo}</span>}
              {c.circunscripcion && <span>· {c.circunscripcion}</span>}
            </p>

            <p className="mt-2 text-xs text-pizarra-500 tabular-nums">
              {c.fecha_alta ? `Desde ${fechaCorta(c.fecha_alta)}` : null}
              {c.fecha_alta && c.fecha_baja ? " · " : null}
              {c.fecha_baja ? `Hasta ${fechaCorta(c.fecha_baja)}` : null}
              {!c.fecha_alta && c.fecha_baja && (
                <span className="ml-2 text-pizarra-500">
                  (no consta la fecha de nombramiento entre lo recopilado)
                </span>
              )}
              {!c.fecha_alta && !c.fecha_baja && "Sin fechas publicadas"}
            </p>

            {c.titulo && (
              <details className="mt-3 text-xs">
                <summary className="cursor-pointer text-marino-700 hover:underline">
                  Documento que lo acredita
                </summary>
                <p className="mt-2 rounded-lg bg-pizarra-50 px-3 py-2 leading-relaxed text-pizarra-700">
                  {c.titulo}
                </p>
                {c.url_original && (
                  <a
                    href={c.url_original}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-1.5 inline-block text-marino-700 underline underline-offset-2"
                  >
                    {c.identificador} · Ver original ↗
                  </a>
                )}
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
