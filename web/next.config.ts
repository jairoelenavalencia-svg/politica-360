import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // `cacheComponents` viene activado por defecto en Next 16 y sirve para
  // cachear partes de una página. Aquí se desactiva a propósito: todas las
  // páginas leen la base de datos en cada visita y deben mostrar el estado
  // real de las fuentes. Una cifra oficial cacheada es una cifra que puede
  // mentir sobre su fecha, y eso es justo lo que este proyecto no puede hacer.
  cacheComponents: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
