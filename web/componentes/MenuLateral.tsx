"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

/**
 * Menú lateral permanente en escritorio, desplegable en móvil.
 *
 * Las secciones que todavía no existen se muestran deshabilitadas y marcadas
 * como "pronto", en vez de ocultarlas o llevar a una página vacía: así se ve
 * de un vistazo qué hay construido y qué no.
 */

type Seccion = {
  href: string;
  etiqueta: string;
  icono: string;
  listo: boolean;
};

const SECCIONES: Seccion[] = [
  { href: "/", etiqueta: "Inicio", icono: "◉", listo: true },
  { href: "/buscador", etiqueta: "Buscador documental", icono: "⌕", listo: true },
  { href: "/economia", etiqueta: "Economía y dinero público", icono: "◫", listo: true },
  { href: "/fuentes", etiqueta: "Fuentes y actualizaciones", icono: "⛉", listo: true },
  { href: "/congreso", etiqueta: "Congreso y Senado", icono: "▤", listo: false },
  { href: "/gobierno", etiqueta: "Gobierno y administraciones", icono: "▣", listo: false },
  { href: "/partidos", etiqueta: "Partidos y representantes", icono: "◑", listo: false },
  { href: "/territorios", etiqueta: "España por territorios", icono: "◈", listo: false },
  { href: "/verificador", etiqueta: "Verificador de información", icono: "✓", listo: false },
  { href: "/asistente", etiqueta: "Asistente político", icono: "◐", listo: false },
];

export default function MenuLateral() {
  const ruta = usePathname();
  const [abierto, setAbierto] = useState(false);

  const enlaces = (
    <nav aria-label="Secciones principales" className="px-3 py-4">
      <ul className="space-y-0.5">
        {SECCIONES.map((s) => {
          const activo = ruta === s.href;

          if (!s.listo) {
            return (
              <li key={s.href}>
                <span
                  className="flex cursor-not-allowed items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-white/35"
                  title="Todavía no está construida"
                >
                  <span aria-hidden="true" className="w-4 text-center">
                    {s.icono}
                  </span>
                  <span className="flex-1">{s.etiqueta}</span>
                  <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] tracking-wide uppercase">
                    Pronto
                  </span>
                </span>
              </li>
            );
          }

          return (
            <li key={s.href}>
              <Link
                href={s.href}
                aria-current={activo ? "page" : undefined}
                onClick={() => setAbierto(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                  activo
                    ? "bg-white font-semibold text-marino-900"
                    : "text-white/85 hover:bg-white/10 hover:text-white"
                }`}
              >
                <span aria-hidden="true" className="w-4 text-center">
                  {s.icono}
                </span>
                <span>{s.etiqueta}</span>
              </Link>
            </li>
          );
        })}
      </ul>

      <div className="mt-6 rounded-lg border border-white/10 bg-white/5 p-3">
        <p className="text-xs leading-relaxed text-white/70">
          <strong className="font-semibold text-ambar-400">
            Plataforma independiente.
          </strong>{" "}
          Sin vínculos con partidos, gobiernos ni instituciones. Toda la
          información procede de fuentes oficiales y lleva su enlace original.
        </p>
      </div>
    </nav>
  );

  return (
    <>
      {/* Botón de menú en móvil */}
      <button
        type="button"
        onClick={() => setAbierto((v) => !v)}
        aria-expanded={abierto}
        aria-controls="menu-lateral"
        className="fixed top-3 left-3 z-50 rounded-lg bg-marino-900 px-3 py-2 text-sm font-medium text-white shadow-lg lg:hidden"
      >
        {abierto ? "✕ Cerrar" : "☰ Menú"}
      </button>

      {abierto && (
        <div
          onClick={() => setAbierto(false)}
          className="fixed inset-0 z-30 bg-marino-950/60 lg:hidden"
          aria-hidden="true"
        />
      )}

      <aside
        id="menu-lateral"
        className={`fixed inset-y-0 left-0 z-40 w-72 overflow-y-auto bg-marino-900 transition-transform lg:translate-x-0 ${
          abierto ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="border-b border-white/10 px-5 pt-16 pb-5 lg:pt-6">
          <Link href="/" className="block">
            <span className="block text-xl font-bold tracking-tight text-white">
              Política <span className="text-ambar-500">360</span>
            </span>
            <span className="mt-0.5 block text-xs text-white/60">
              Infórmate. Comprende. Participa.
            </span>
          </Link>
        </div>
        {enlaces}
      </aside>
    </>
  );
}
