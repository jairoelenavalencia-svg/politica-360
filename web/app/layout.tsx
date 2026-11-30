import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import MenuLateral from "@/componentes/MenuLateral";
import BuscadorGlobal from "@/componentes/BuscadorGlobal";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Política 360 — Información política oficial y verificable",
    template: "%s · Política 360",
  },
  description:
    "Plataforma independiente para consultar la actividad política española " +
    "a partir de fuentes oficiales, con enlace al documento original y fecha " +
    "de actualización en cada dato.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es">
      <body className="antialiased">
        <a href="#contenido" className="saltar-al-contenido">
          Saltar al contenido principal
        </a>

        <MenuLateral />

        <div className="lg:pl-72">
          <header className="sticky top-0 z-20 border-b border-pizarra-200 bg-white/95 backdrop-blur">
            <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3 pl-28 lg:px-8 lg:pl-8">
              {/* El buscador lee la consulta de la URL, así que necesita
                  un límite de Suspense para no bloquear el renderizado. */}
              <Suspense
                fallback={
                  <div className="h-10 flex-1 rounded-xl bg-pizarra-100" />
                }
              >
                <BuscadorGlobal />
              </Suspense>
            </div>
          </header>

          <main id="contenido" className="mx-auto max-w-6xl px-4 py-8 lg:px-8">
            {children}
          </main>

          <footer className="mt-16 border-t border-pizarra-200 bg-white">
            <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-pizarra-500 lg:px-8">
              <p className="mb-3 font-semibold text-pizarra-900">Política 360</p>
              <p className="mb-3 max-w-2xl leading-relaxed">
                Proyecto independiente, sin vínculo con ningún partido político,
                gobierno ni institución. La información procede de fuentes
                oficiales y cada dato enlaza con su documento original. Los
                textos que dan fe son los publicados por los organismos
                correspondientes.
              </p>
              <p className="max-w-2xl leading-relaxed">
                Si detectas un error o quieres ejercer tus derechos de
                rectificación, puedes comunicarlo. Las correcciones se publican
                sin borrar el historial.
              </p>
              <p className="mt-4">
                <Link
                  href="/fuentes"
                  className="font-medium text-marino-700 underline underline-offset-2 hover:text-marino-900"
                >
                  Ver todas las fuentes y cuándo se consultaron
                </Link>
              </p>
            </div>
          </footer>
        </div>
      </body>
    </html>
  );
}
