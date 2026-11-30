import Link from "next/link";

/**
 * Sello de procedencia.
 *
 * Es el componente más importante de Política 360: ningún dato debería
 * aparecer en pantalla sin uno. Cumple tres funciones a la vez:
 *
 *  1. Obligación legal. El Congreso, entre otros, exige citar la fuente y la
 *     fecha de última actualización de lo que se reutiliza.
 *  2. Confianza. El lector puede ir al documento original y comprobarlo.
 *  3. Honestidad. Si un dato es viejo, se ve que es viejo.
 */

function formatearFecha(valor: string | null | undefined): string | null {
  if (!valor) return null;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return null;
  return fecha.toLocaleDateString("es-ES", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

function formatearFechaHora(valor: string | null | undefined): string | null {
  if (!valor) return null;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return null;
  return fecha.toLocaleString("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function SelloFuente({
  fuente,
  fechaPublicacion,
  fechaActualizacion,
  ultimaConsulta,
  urlOriginal,
  compacto = false,
}: {
  fuente: string;
  fechaPublicacion?: string | null;
  fechaActualizacion?: string | null;
  ultimaConsulta?: string | null;
  urlOriginal?: string | null;
  compacto?: boolean;
}) {
  const publicacion = formatearFecha(fechaPublicacion);
  const actualizacion = formatearFecha(fechaActualizacion);
  const consulta = formatearFechaHora(ultimaConsulta);

  if (compacto) {
    return (
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-pizarra-500">
        <span className="inline-flex items-center gap-1.5 font-medium text-pizarra-700">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 rounded-full bg-ambar-500"
          />
          {fuente}
        </span>
        {publicacion && <span>· {publicacion}</span>}
        {urlOriginal && (
          <Link
            href={urlOriginal}
            target="_blank"
            rel="noopener noreferrer"
            className="underline decoration-pizarra-200 underline-offset-2 hover:text-marino-700 hover:decoration-marino-700"
          >
            Ver original ↗
          </Link>
        )}
      </p>
    );
  }

  return (
    <div className="rounded-lg border border-ambar-500/40 bg-ambar-100/50 px-4 py-3">
      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold tracking-wide text-ambar-900 uppercase">
        <span
          aria-hidden="true"
          className="inline-block h-2 w-2 rounded-full bg-ambar-500"
        />
        Procedencia
      </p>
      <dl className="space-y-1 text-sm text-pizarra-700">
        <div className="flex flex-wrap gap-x-2">
          <dt className="font-medium">Fuente:</dt>
          <dd>{fuente}</dd>
        </div>
        {publicacion && (
          <div className="flex flex-wrap gap-x-2">
            <dt className="font-medium">Publicado:</dt>
            <dd>{publicacion}</dd>
          </div>
        )}
        {actualizacion && (
          <div className="flex flex-wrap gap-x-2">
            <dt className="font-medium">Actualizado en origen:</dt>
            <dd>{actualizacion}</dd>
          </div>
        )}
        {consulta && (
          <div className="flex flex-wrap gap-x-2">
            <dt className="font-medium">Consultado por nosotros:</dt>
            <dd>{consulta}</dd>
          </div>
        )}
      </dl>
      {urlOriginal && (
        <Link
          href={urlOriginal}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2.5 inline-flex items-center gap-1 text-sm font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
        >
          Consultar el documento oficial ↗
        </Link>
      )}
    </div>
  );
}

/** Aviso de que lo mostrado no sustituye al documento oficial. */
export function AvisoNoOficial({ condiciones }: { condiciones?: string | null }) {
  return (
    <aside className="rounded-lg border border-pizarra-200 bg-white px-4 py-3 text-sm text-pizarra-700">
      <p className="mb-1 font-semibold text-pizarra-900">
        Esto no es el texto oficial
      </p>
      <p>
        Política 360 reproduce información publicada por organismos oficiales.
        El texto que da fe es el publicado por el organismo correspondiente,
        enlazado arriba.
      </p>
      {condiciones && (
        <p className="mt-2 text-xs text-pizarra-500">
          Condiciones de reutilización: {condiciones}
        </p>
      )}
    </aside>
  );
}
