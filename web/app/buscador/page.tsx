import Link from "next/link";
import type { Metadata } from "next";
import { buscarDocumentos } from "@/lib/consultas";
import { bdDisponible } from "@/lib/db";
import { fechaCorta, numero } from "@/lib/formato";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Buscador documental" };

/** Resalta los términos encontrados, marcados por PostgreSQL con << >>. */
function Extracto({ texto }: { texto: string }) {
  const trozos = texto.split(/(<<[^>]*>>)/g);
  return (
    <p className="mt-1.5 text-sm leading-relaxed text-pizarra-700">
      {trozos.map((trozo, i) =>
        trozo.startsWith("<<") && trozo.endsWith(">>") ? (
          <mark
            key={i}
            className="rounded bg-ambar-100 px-0.5 font-medium text-ambar-900"
          >
            {trozo.slice(2, -2)}
          </mark>
        ) : (
          <span key={i}>{trozo}</span>
        ),
      )}
    </p>
  );
}

export default async function Buscador({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  const consulta = (q ?? "").trim();

  if (!(await bdDisponible())) {
    return (
      <p className="rounded-xl border border-rojo-600/30 bg-rojo-100 px-5 py-4 text-sm text-pizarra-700">
        La base de datos no responde, así que no se puede buscar.
      </p>
    );
  }

  const resultados = consulta ? await buscarDocumentos(consulta) : [];

  return (
    <div>
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-pizarra-900">
          Buscador documental
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-pizarra-500">
          Busca dentro del texto completo de los documentos oficiales
          recopilados. La búsqueda es literal: encuentra documentos que
          contienen esas palabras, sin interpretarlas.
        </p>
      </header>

      {!consulta ? (
        <div className="rounded-xl border border-pizarra-200 bg-white px-6 py-10 text-center">
          <p className="text-sm text-pizarra-500">
            Escribe en el buscador de arriba para empezar.
          </p>
          <p className="mt-3 text-xs text-pizarra-500">
            Por ejemplo:{" "}
            {["vivienda", "subvenciones", "real decreto"].map((ej) => (
              <Link
                key={ej}
                href={`/buscador?q=${encodeURIComponent(ej)}`}
                className="mr-2 inline-block rounded-full border border-pizarra-200 px-3 py-1 font-medium text-marino-700 hover:border-marino-600 hover:bg-pizarra-50"
              >
                {ej}
              </Link>
            ))}
          </p>
        </div>
      ) : (
        <>
          <p className="mb-4 text-sm text-pizarra-500">
            {resultados.length === 0
              ? "Ningún documento recopilado contiene esos términos."
              : `${numero(resultados.length)} ${resultados.length === 1 ? "resultado" : "resultados"} para «${consulta}»`}
          </p>

          {resultados.length === 0 && (
            <div className="rounded-xl border border-pizarra-200 bg-white px-6 py-8">
              <p className="text-sm leading-relaxed text-pizarra-700">
                <strong className="font-semibold">
                  Que no aparezca no significa que no exista.
                </strong>{" "}
                Significa solo que no está entre los documentos que Política 360
                ha recopilado hasta ahora. La recopilación todavía cubre un
                periodo corto.
              </p>
            </div>
          )}

          <ul className="space-y-3">
            {resultados.map((r) => (
              <li
                key={r.id}
                className="rounded-xl border border-pizarra-200 bg-white p-5"
              >
                <Link href={`/documento/${r.id}`} className="group block">
                  <h2 className="text-base leading-snug font-semibold text-pizarra-900 group-hover:text-marino-700 group-hover:underline">
                    {r.titulo ?? r.identificador_oficial}
                  </h2>
                </Link>
                {r.extracto && <Extracto texto={r.extracto} />}
                <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-pizarra-500">
                  <span className="inline-flex items-center gap-1.5 font-medium text-pizarra-700">
                    <span
                      aria-hidden="true"
                      className="inline-block h-2 w-2 rounded-full bg-ambar-500"
                    />
                    {r.fuente_nombre}
                  </span>
                  <span>· {r.identificador_oficial}</span>
                  {r.fecha_publicacion && (
                    <span>· {fechaCorta(r.fecha_publicacion)}</span>
                  )}
                  <a
                    href={r.url_original}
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
        </>
      )}
    </div>
  );
}
