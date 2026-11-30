"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

/** Buscador global, siempre accesible desde la cabecera (atajo: Ctrl + K). */
export default function BuscadorGlobal() {
  const router = useRouter();
  const parametros = useSearchParams();
  const [texto, setTexto] = useState(parametros.get("q") ?? "");
  const campo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function atajo(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        campo.current?.focus();
        campo.current?.select();
      }
    }
    window.addEventListener("keydown", atajo);
    return () => window.removeEventListener("keydown", atajo);
  }, []);

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        if (texto.trim()) {
          router.push(`/buscador?q=${encodeURIComponent(texto.trim())}`);
        }
      }}
      className="flex-1"
    >
      <label htmlFor="busqueda-global" className="sr-only">
        Buscar en documentos oficiales
      </label>
      <div className="relative">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-pizarra-500"
        >
          ⌕
        </span>
        <input
          id="busqueda-global"
          ref={campo}
          type="search"
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder="Buscar en leyes, disposiciones y documentos oficiales…"
          className="w-full rounded-xl border border-pizarra-200 bg-pizarra-50 py-2.5 pr-16 pl-10 text-sm text-pizarra-900 placeholder:text-pizarra-500 focus:border-marino-600 focus:bg-white focus:outline-none"
        />
        <kbd className="pointer-events-none absolute top-1/2 right-3 hidden -translate-y-1/2 rounded border border-pizarra-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-pizarra-500 sm:block">
          Ctrl K
        </kbd>
      </div>
    </form>
  );
}
