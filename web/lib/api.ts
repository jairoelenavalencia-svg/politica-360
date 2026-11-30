/**
 * Cliente de la API de inteligencia documental (FastAPI + Ollama).
 *
 * Esta API puede no estar en marcha: corre aparte y necesita Ollama. Por eso
 * todas las funciones devuelven un objeto con `disponible`, en vez de lanzar
 * errores. La web tiene que poder decir "esto ahora no funciona y por qué",
 * no romperse ni, mucho peor, inventarse una respuesta.
 */

const API = process.env.P360_API_URL ?? "http://127.0.0.1:8000";

export type DocumentoCitado = {
  identificador: string;
  titulo: string | null;
  url: string;
  fuente: string;
  fecha: string | null;
  postura?: string;
};

export type RespuestaAsistente = {
  estado: "respondida" | "sin_evidencia" | "bloqueada" | "sin_modelo";
  texto: string;
  documentos: DocumentoCitado[];
  avisos: string[];
  cifras_sin_respaldo: string[];
  fragmentos: {
    identificador: string;
    titulo: string | null;
    texto: string;
    url: string;
    fuente: string;
    fecha: string | null;
  }[];
};

export type ResultadoVerificacion = {
  veredicto: string;
  etiqueta: string;
  explicacion: string;
  afirmacion: string;
  documentos: DocumentoCitado[];
  avisos: string[];
  evaluaciones: {
    identificador: string;
    titulo: string | null;
    url: string;
    fuente: string;
    postura: string;
    motivo: string;
    texto: string;
  }[];
};

export type Salud = {
  base_de_datos: boolean;
  ollama: boolean;
  mensaje_ollama: string;
  busqueda_por_sentido: boolean;
  documentos?: number;
  fragmentos?: number;
  vectores?: number;
};

async function llamar<T>(
  ruta: string,
  cuerpo?: unknown,
  segundos = 300,
): Promise<{ disponible: true; datos: T } | { disponible: false; motivo: string }> {
  try {
    const respuesta = await fetch(`${API}${ruta}`, {
      method: cuerpo ? "POST" : "GET",
      headers: cuerpo ? { "Content-Type": "application/json" } : undefined,
      body: cuerpo ? JSON.stringify(cuerpo) : undefined,
      signal: AbortSignal.timeout(segundos * 1000),
      cache: "no-store",
    });
    if (!respuesta.ok) {
      return {
        disponible: false,
        motivo: `La API respondió con el código ${respuesta.status}.`,
      };
    }
    return { disponible: true, datos: (await respuesta.json()) as T };
  } catch {
    return {
      disponible: false,
      motivo:
        "No se puede contactar con el servicio de inteligencia documental. " +
        "Arráncalo con: uvicorn politica360.api:app --port 8000",
    };
  }
}

export const comprobarSalud = () => llamar<Salud>("/salud", undefined, 10);

export const preguntarAsistente = (texto: string) =>
  llamar<RespuestaAsistente>("/preguntar", { texto });

export const verificarAfirmacion = (texto: string) =>
  llamar<ResultadoVerificacion>("/verificar", { texto });
