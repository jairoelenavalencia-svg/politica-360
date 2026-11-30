import { conUnidad, nombrePeriodo } from "@/lib/formato";

/**
 * Gráfico de evolución en SVG puro.
 *
 * Sin librería de gráficos a propósito: para una línea con ejes no compensa
 * añadir una dependencia de cientos de kilobytes que además obligaría a
 * renderizar en el navegador. Esto se genera en el servidor y llega ya hecho.
 *
 * Accesibilidad: el gráfico es decorativo para un lector de pantalla; los
 * datos van además en una tabla real, oculta visualmente pero legible.
 */
export default function GraficoLinea({
  datos,
  unidad,
  periodicidad,
  titulo,
  alto = 180,
}: {
  datos: { periodo: string; valor: number }[];
  unidad: string | null;
  periodicidad: string | null;
  titulo: string;
  alto?: number;
}) {
  if (datos.length < 2) {
    return (
      <p className="py-8 text-center text-sm text-pizarra-500">
        Todavía no hay suficientes datos para dibujar la evolución.
      </p>
    );
  }

  const ancho = 600;
  // El margen izquierdo deja sitio a etiquetas con signo negativo: con 44px,
  // "−26,4 %" se salía del lienzo y el signo menos quedaba cortado, con lo
  // que una caída del PIB se leía como una subida.
  const margen = { arriba: 12, derecha: 8, abajo: 24, izquierda: 60 };
  const anchoUtil = ancho - margen.izquierda - margen.derecha;
  const altoUtil = alto - margen.arriba - margen.abajo;

  const valores = datos.map((d) => d.valor);
  let minimo = Math.min(...valores);
  let maximo = Math.max(...valores);
  if (minimo === maximo) {
    minimo -= 1;
    maximo += 1;
  }
  // Un poco de aire arriba y abajo para que la línea no toque los bordes.
  const margenValor = (maximo - minimo) * 0.12;
  minimo -= margenValor;
  maximo += margenValor;

  const x = (i: number) =>
    margen.izquierda + (i / (datos.length - 1)) * anchoUtil;
  const y = (v: number) =>
    margen.arriba + altoUtil - ((v - minimo) / (maximo - minimo)) * altoUtil;

  const linea = datos.map((d, i) => `${x(i)},${y(d.valor)}`).join(" ");

  // Si la serie cruza el cero (una caída del PIB, por ejemplo), el área se
  // rellena desde el cero y no desde el fondo del gráfico. Rellenando desde
  // abajo, un valor negativo se vería como una barra llena hacia arriba, que
  // es justo la lectura contraria a la real.
  const cruzaCero = minimo < 0 && maximo > 0;
  const baseArea = cruzaCero ? y(0) : margen.arriba + altoUtil;
  const area =
    `${margen.izquierda},${baseArea} ${linea} ` +
    `${x(datos.length - 1)},${baseArea}`;

  const referencias = [maximo, cruzaCero ? 0 : (maximo + minimo) / 2, minimo];
  const primero = datos[0];
  const ultimo = datos[datos.length - 1];

  return (
    <figure className="m-0">
      <svg
        viewBox={`0 0 ${ancho} ${alto}`}
        className="h-auto w-full"
        role="img"
        aria-label={`Evolución de ${titulo} entre ${nombrePeriodo(primero.periodo, periodicidad)} y ${nombrePeriodo(ultimo.periodo, periodicidad)}`}
      >
        <defs>
          <linearGradient id="degradado-area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#245da8" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#245da8" stopOpacity="0" />
          </linearGradient>
        </defs>

        {referencias.map((valor, i) => (
          <g key={i}>
            <line
              x1={margen.izquierda}
              x2={ancho - margen.derecha}
              y1={y(valor)}
              y2={y(valor)}
              stroke="#dde1e8"
              strokeWidth="1"
              strokeDasharray={i === 2 ? "0" : "3 3"}
            />
            <text
              x={margen.izquierda - 8}
              y={y(valor) + 4}
              textAnchor="end"
              className="fill-pizarra-500"
              style={{ fontSize: "11px" }}
            >
              {conUnidad(valor, unidad)}
            </text>
          </g>
        ))}

        <polygon points={area} fill="url(#degradado-area)" />
        <polyline
          points={linea}
          fill="none"
          stroke="#245da8"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <circle cx={x(datos.length - 1)} cy={y(ultimo.valor)} r="4.5" fill="#245da8" />
        <circle cx={x(datos.length - 1)} cy={y(ultimo.valor)} r="8" fill="#245da8" fillOpacity="0.2" />

        <text
          x={margen.izquierda}
          y={alto - 6}
          className="fill-pizarra-500"
          style={{ fontSize: "11px" }}
        >
          {nombrePeriodo(primero.periodo, periodicidad)}
        </text>
        <text
          x={ancho - margen.derecha}
          y={alto - 6}
          textAnchor="end"
          className="fill-pizarra-500"
          style={{ fontSize: "11px" }}
        >
          {nombrePeriodo(ultimo.periodo, periodicidad)}
        </text>
      </svg>

      <table className="sr-only">
        <caption>{titulo}</caption>
        <thead>
          <tr>
            <th scope="col">Periodo</th>
            <th scope="col">Valor</th>
          </tr>
        </thead>
        <tbody>
          {datos.map((d) => (
            <tr key={d.periodo}>
              <th scope="row">{nombrePeriodo(d.periodo, periodicidad)}</th>
              <td>{conUnidad(d.valor, unidad)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
