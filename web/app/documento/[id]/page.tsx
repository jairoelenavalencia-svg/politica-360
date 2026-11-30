import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { documentoPorId, versionesDocumento } from "@/lib/consultas";
import SelloFuente, { AvisoNoOficial } from "@/componentes/SelloFuente";
import { fechaCorta, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const doc = await documentoPorId(Number(id));
  return { title: doc?.titulo ?? "Documento" };
}

export default async function FichaDocumento({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const numeroId = Number(id);
  if (!Number.isInteger(numeroId)) notFound();

  const doc = await documentoPorId(numeroId);
  if (!doc) notFound();

  const versiones = await versionesDocumento(numeroId);
  const meta = (doc.metadatos ?? {}) as Record<string, unknown>;
  const materias = Array.isArray(meta.materias) ? (meta.materias as string[]) : [];

  return (
    <article className="mx-auto max-w-3xl">
      <header className="mb-6">
        <p className="mb-2 flex flex-wrap items-center gap-2 text-xs">
          {typeof meta.rango === "string" && (
            <span className="rounded bg-marino-900 px-2 py-1 font-medium text-white">
              {meta.rango}
            </span>
          )}
          <span className="font-medium text-pizarra-500">
            {doc.identificador_oficial}
          </span>
        </p>
        <h1 className="text-2xl leading-tight font-bold tracking-tight text-pizarra-900">
          {doc.titulo ?? doc.identificador_oficial}
        </h1>
        {typeof meta.departamento === "string" && (
          <p className="mt-2 text-sm text-pizarra-500">{meta.departamento}</p>
        )}
      </header>

      <div className="mb-6 space-y-3">
        <SelloFuente
          fuente={doc.fuente_nombre}
          fechaPublicacion={doc.fecha_publicacion}
          fechaActualizacion={doc.fecha_actualizacion_origen}
          ultimaConsulta={doc.ultima_consulta}
          urlOriginal={doc.url_original}
        />
        <AvisoNoOficial condiciones={doc.condiciones_reutilizacion} />
      </div>

      {materias.length > 0 && (
        <section className="mb-6">
          <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
            Materias
          </h2>
          <ul className="flex flex-wrap gap-2">
            {materias.map((m) => (
              <li
                key={m}
                className="rounded-full border border-pizarra-200 bg-white px-3 py-1 text-xs text-pizarra-700"
              >
                {m}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-pizarra-500">
            Clasificación asignada por el propio organismo, no por Política 360.
          </p>
        </section>
      )}

      {/* Historial: la pieza que demuestra que no reescribimos nada */}
      <section className="mb-6">
        <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
          Historial de versiones
        </h2>
        <ul className="divide-y divide-pizarra-100 overflow-hidden rounded-xl border border-pizarra-200 bg-white text-sm">
          {versiones.map((v) => (
            <li
              key={v.numero_version}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3"
            >
              <span className="font-medium text-pizarra-900">
                Versión {v.numero_version}
              </span>
              {v.es_vigente && (
                <span className="rounded bg-verde-100 px-1.5 py-0.5 text-xs font-medium text-verde-600">
                  vigente
                </span>
              )}
              <span className="text-xs text-pizarra-500">
                detectada el {fechaCorta(v.detectado_en)} ·{" "}
                {numero(v.bytes)} bytes
              </span>
              <code className="ml-auto text-[11px] text-pizarra-500">
                {v.hash_contenido.slice(0, 12)}…
              </code>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs leading-relaxed text-pizarra-500">
          Si el organismo modifica este documento, se guarda una versión nueva
          y la anterior se conserva. Nunca se sobrescribe lo publicado antes.
        </p>
      </section>

      {doc.contenido_texto ? (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-pizarra-900">
            Texto recopilado
          </h2>
          <div className="max-h-[34rem] overflow-y-auto rounded-xl border border-pizarra-200 bg-white px-5 py-4">
            <div className="space-y-3 text-sm leading-relaxed whitespace-pre-wrap text-pizarra-700">
              {doc.contenido_texto}
            </div>
          </div>
          <p className="mt-2 text-xs text-pizarra-500">
            Texto extraído del documento oficial, sin modificar. Puede perder
            formato, tablas o notas al pie respecto al original.
          </p>
        </section>
      ) : (
        <p className="rounded-xl border border-dashed border-pizarra-200 bg-white px-5 py-6 text-center text-sm text-pizarra-500">
          De este documento se guardaron los metadatos, pero no el texto
          completo.
        </p>
      )}
    </article>
  );
}
