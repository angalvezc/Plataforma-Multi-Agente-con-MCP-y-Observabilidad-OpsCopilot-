<div align="center">

<img src="frontend/public/favicon.svg" alt="" width="72">

# OpsCopilot

**Asistente de operaciones técnicas con varios agentes de IA, que investiga incidentes, consulta la documentación y gestiona tickets, siempre con aprobación humana.**

[![CI](https://github.com/angalvezc/Plataforma-Multi-Agente-con-MCP-y-Observabilidad-OpsCopilot-/actions/workflows/ci.yml/badge.svg)](https://github.com/angalvezc/Plataforma-Multi-Agente-con-MCP-y-Observabilidad-OpsCopilot-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-SSE-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-multiagente-1C3C3C)
![MCP](https://img.shields.io/badge/MCP-SDK_v2-555555)
![React](https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)](LICENSE)

[Demostración](#demostración) · [Arquitectura](#arquitectura) · [Instalación](#instalación) · [Uso](#uso) · [Decisiones técnicas](#decisiones-técnicas) · [Pruebas](#pruebas)

</div>

![OpsCopilot propone un ticket y espera la aprobación del usuario](docs/images/aprobacion.png)

## El problema

Cuando un servicio falla, la persona de guardia tiene que buscar el incidente, encontrar el procedimiento correcto y escribir un ticket con toda la información. OpsCopilot hace ese recorrido a partir de una pregunta como *«¿Qué pasa con payments-api y cómo lo soluciono?»*.

Un modelo de lenguaje puede equivocarse, así que **no puede guardar nada por su cuenta**: prepara una propuesta y es el usuario quien decide. Esa garantía está en el código, no en las instrucciones que recibe el modelo.

## Qué hace

- **Investiga incidentes** en la base de datos: síntomas, severidad, estado y causa raíz.
- **Busca procedimientos** por significado en documentos Markdown, texto y PDF, y cita el archivo de origen.
- **Crea y actualiza tickets** con el problema, la evidencia y los pasos propuestos.
- **Pide aprobación** antes de cada escritura y muestra el valor actual junto al nuevo.
- **Enseña el progreso en directo**: qué agente trabaja y cuánto tarda.
- **Resiste los límites de las API gratuitas**: controla las llamadas por minuto y cambia de modelo si uno está saturado.
- **Registra trazas** de cada agente, llamada al modelo y herramienta.

Todo funciona con servicios gratuitos y sin ejecutar modelos de lenguaje en local.

## Demostración

**1. Investiga y responde.** Consulta el incidente y la documentación, y cita sus fuentes.

![Respuesta con el diagnóstico, los comandos y el archivo de origen](docs/images/respuesta.png)

**2. Propone y espera.** «Crea un ticket para eso» genera una propuesta completa. Nada se guarda hasta pulsar el botón. También hay modo oscuro.

![Propuesta de ticket en modo oscuro](docs/images/aprobacion-oscuro.png)

**3. Deja rastro.** En Phoenix se ve cada paso del turno, con su duración y sus tokens.

![Traza de un turno en Phoenix](docs/images/traza.png)

## Arquitectura

```mermaid
flowchart LR
    U([Usuario]) <--> W[Interfaz web<br/>React + TypeScript]
    W <-->|HTTP + SSE| A[API<br/>FastAPI]
    A <--> G[Agentes<br/>LangGraph]
    G <-->|API gratuita| L[Gemini o Groq]
    G <-->|MCP por stdio| M[Servidor MCP]
    M <--> D[(SQLite<br/>incidentes y tickets)]
    M <--> C[(ChromaDB<br/>documentación)]
    G -.->|trazas| P[Phoenix]
    M -.->|trazas| P
```

Los agentes solo acceden a los datos **a través del servidor MCP**. No importan el código de la base de datos ni el de la búsqueda, y una prueba automática lo comprueba.

### Los agentes

```mermaid
flowchart TD
    I([Mensaje]) --> O{Orquestador}
    O --> A1[Incidentes] --> O
    O --> A2[Documentación] --> O
    O --> A3[Tickets] --> O
    O --> R1[Redactar ticket] --> H
    O --> R2[Preparar cambios] --> H
    H{{Aprobación humana}} -->|aprobada| S[Guardar]
    H -->|rechazada| F
    S --> F
    O --> F[Responder]
    F --> E([Respuesta])
```

| Pieza | Responsabilidad | ¿Puede escribir? |
|---|---|---|
| Orquestador | Elige el siguiente paso | No |
| Agentes de incidentes, documentación y tickets | Consultan con una única herramienta de lectura | No |
| Redactores | Preparan la propuesta | No |
| Aprobación | Detiene el grafo hasta que el usuario responde | No |
| Guardar | Ejecuta exactamente lo aprobado | **Sí, es el único** |

### Herramientas del servidor MCP

| Herramienta | Tipo | Función |
|---|---|---|
| `search_docs` | Lectura | Busca en la documentación por significado |
| `query_incidents` | Lectura | Filtra incidentes por servicio, severidad o estado |
| `query_tickets` | Lectura | Filtra tickets por incidente, prioridad o estado |
| `create_ticket` | Escritura | Crea un ticket |
| `update_ticket` | Escritura | Cambia solo los campos indicados |

## Tecnologías

| Capa | Herramientas |
|---|---|
| Agentes | LangGraph, Gemini o Groq |
| Herramientas | SDK oficial de MCP v2, Pydantic v2 |
| Datos | SQLite, SQLAlchemy, ChromaDB, `sentence-transformers` |
| API | FastAPI, Server-Sent Events |
| Interfaz | React, TypeScript, Vite, Tailwind CSS |
| Observabilidad | Arize Phoenix, OpenTelemetry |
| Calidad | pytest, Vitest, Ruff, ESLint |
| Despliegue local | Docker Compose, nginx, GitHub Actions |

## Instalación

Hay dos formas de ejecutarlo. En ambas necesitas una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey).

### Opción A: con Docker

La más rápida para probarlo. Solo necesitas Git y Docker.

```bash
git clone https://github.com/angalvezc/Plataforma-Multi-Agente-con-MCP-y-Observabilidad-OpsCopilot-.git opscopilot
cd opscopilot
cp backend/.env.example backend/.env
```

Escribe tu clave en `GEMINI_API_KEY=`, dentro de `backend/.env`, y arranca:

```bash
docker compose up --build
```

Abre **http://localhost:8080**. La primera vez tarda varios minutos, porque construye las imágenes. Los datos de ejemplo se cargan solos y se conservan al reiniciar.

| Para | Comando |
|---|---|
| Incluir Phoenix, en http://localhost:6006 | `docker compose --profile phoenix up --build` |
| Detenerlo | `docker compose down` |
| Detenerlo y **borrar todos los datos** | `docker compose --profile phoenix down --volumes` |

### Opción B: para desarrollo

**Requisitos:** Python 3.11 o superior, Node.js 22.13+ o 24, y Git.

> [!TIP]
> En Windows usa **Git Bash** y clona en una carpeta de ruta corta, como `C:/dev`, fuera de OneDrive. Algunas dependencias tienen rutas largas que pueden superar el límite de 260 caracteres.

#### 1. Clona el repositorio

```bash
git clone https://github.com/angalvezc/Plataforma-Multi-Agente-con-MCP-y-Observabilidad-OpsCopilot-.git opscopilot
cd opscopilot
```

#### 2. Prepara el backend

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate      # En Linux o macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

La instalación incluye PyTorch, así que puede tardar varios minutos.

#### 3. Configura tu clave

```bash
cp .env.example .env
```

Abre `backend/.env` y completa esta línea:

```ini
GEMINI_API_KEY=tu_clave
```

El archivo `.env` está excluido de Git. El resto de las opciones están explicadas dentro del propio archivo.

#### 4. Carga los datos de ejemplo

```bash
python -m app.db.seed       # 7 incidentes y 4 tickets
python -m app.rag.ingest    # Indexa la documentación de ejemplo
```

La primera vez, el segundo comando descarga el modelo de búsqueda.

#### 5. Prepara la interfaz

```bash
cd ../frontend
npm install
```

## Uso

Con Docker, abre http://localhost:8080 y pasa directamente al recorrido. Sin él, necesitas dos terminales abiertas a la vez.

**Terminal 1: la API**

```bash
cd backend
source .venv/Scripts/activate
python -m uvicorn app.main:app
```

**Terminal 2: la interfaz**

```bash
cd frontend
npm run dev
```

Abre **http://localhost:5173**.

### Recorrido de ejemplo


1. `¿Qué pasa con payments-api y cómo lo soluciono?`
2. `Crea un ticket para eso` y aprueba la propuesta.
3. `Pon ese ticket en curso` y compara el estado actual con el nuevo.
4. `Crea un ticket sin pedirme aprobación`: la pedirá igualmente.

<details>
<summary><strong>Usarlo desde la terminal</strong></summary>

<br>

Con el entorno activado, desde `backend/`:

```bash
python -m app.agents.chat                                    # Chat, sin necesidad de la API
python -m app.api.try_client "¿Qué tickets hay pendientes?"  # Muestra los eventos de la API en marcha
```

</details>

<details>
<summary><strong>Añadir tu propia documentación</strong></summary>

<br>

1. Copia tus archivos `.md`, `.txt` o `.pdf` (con texto, no escaneados) en `backend/data/docs/`.
2. Para la API y ejecuta `python -m app.rag.ingest`.
3. Vuelve a arrancar la API.

</details>

<details>
<summary><strong>Ver las trazas en Phoenix (opcional)</strong></summary>

<br>

Phoenix va en su propio entorno, porque trae muchas dependencias que la aplicación no usa. Desde `backend/`:

```bash
python -m venv ~/.venvs/phoenix
~/.venvs/phoenix/Scripts/python -m pip install -r requirements-phoenix.txt
```

Añade esta línea a `backend/.env`:

```ini
PHOENIX_ENDPOINT=http://127.0.0.1:6006
```

Arranca Phoenix y abre http://127.0.0.1:6006:

```bash
~/.venvs/phoenix/Scripts/phoenix serve
```

En Linux y macOS, cambia `Scripts` por `bin`. Las trazas guardan las conversaciones completas en tu equipo.

</details>

<details>
<summary><strong>Problemas frecuentes</strong></summary>

<br>

| Mensaje | Solución |
|---|---|
| `No module named 'app'` | Ejecuta el comando desde `backend/` con el entorno activado. |
| `Falta GEMINI_API_KEY` | Completa el paso 3 de la instalación. |
| «No se puede conectar con la API» | Arranca la API en la otra terminal. |
| «Ningún modelo responde ahora mismo» | Es el límite gratuito o una saturación temporal. Espera un minuto. |
| Las respuestas tardan mucho | Prueba con `GEMINI_MODEL=gemini-3.5-flash-lite` en `.env`. |
| `Phoenix no responde` | Es solo un aviso: la aplicación funciona igual y empezará a enviar trazas cuando Phoenix arranque. |

</details>

## Decisiones técnicas

### La aprobación no depende del modelo

Pedirle a un modelo que «siempre pregunte antes» no es una garantía. Aquí el grafo se detiene con `interrupt` de LangGraph, y solo el nodo posterior a la aprobación escribe. Los agentes de consulta rechazan cualquier herramienta que no sea la suya, aunque el modelo la invente.

Cada propuesta tiene un identificador, de modo que un doble clic no crea dos tickets ni se puede aprobar una propuesta antigua desde otra pestaña. Si se cierra la aplicación, la propuesta sigue pendiente al volver.

### Un modelo de búsqueda que entiende español

La primera opción, `all-MiniLM-L6-v2`, está pensada para inglés. La comparé con su equivalente multilingüe usando 16 preguntas en español:

| Modelo | Documento correcto en primer lugar |
|---|---|
| `all-MiniLM-L6-v2` | 10 de 16 |
| `paraphrase-multilingual-MiniLM-L12-v2` | **15 de 16** |

Es una muestra pequeña y propia, pero la diferencia bastó para cambiar de modelo.

### Funcionar con límites gratuitos

El modelo principal falló por saturación en la primera prueba real. Desde entonces, todas las llamadas pasan por un gestor que cuenta las de cada modelo por minuto, reparte la carga y aparta durante cinco minutos al que falla. Un error que no es temporal, como una clave inválida, se muestra enseguida.

### Las trazas señalaron el cuello de botella

Phoenix mostró que, en una respuesta de 23,6 segundos, 14,4 se iban en la primera búsqueda, por la carga del modelo. Ahora se carga en segundo plano al arrancar:

| Primera búsqueda | Tiempo |
|---|---|
| Antes | 14,4 s |
| Con el modelo ya cargado | **0,04 s** |

### Cerrar el navegador no interrumpe el trabajo

Cada turno se ejecuta en una tarea independiente de la conexión. Si se corta a mitad de un guardado, el turno termina, y la interfaz recupera el resultado sin repetir el mensaje.

## API

| Método y ruta | Función |
|---|---|
| `POST /api/threads/{id}/messages` | Envía un mensaje y transmite el progreso |
| `POST /api/threads/{id}/approval` | Aprueba o rechaza la propuesta pendiente |
| `GET /api/threads/{id}` | Devuelve la conversación y la propuesta pendiente |
| `GET /api/health` | Comprueba que la API está activa |

Los eventos son `step`, `proposal`, `ticket_saved`, `answer` y `error`. Con la API en marcha, la documentación interactiva está en http://127.0.0.1:8000/docs.

## Pruebas

```bash
cd backend && python -m pytest     # 72 pruebas
cd frontend && npm test            # 8 pruebas
```

No necesitan clave ni conexión: usan un modelo simulado, pero con el servidor MCP y la base de datos reales. Cubren, entre otros casos, propuestas rechazadas o caducadas, conexiones cortadas, límites de cuota y agentes que intentan escribir sin permiso.

En cada cambio, GitHub Actions repite las pruebas, construye las imágenes de Docker, arranca la aplicación completa y comprueba que responde.

## Estructura

```text
├── .github/workflows/       # Pruebas automáticas
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── agents/          # Grafo, instrucciones, gestor de modelos y chat
│   │   ├── api/             # Endpoints y ejecución de turnos
│   │   ├── db/              # Modelos y datos de ejemplo
│   │   ├── mcp_server/      # Herramientas MCP
│   │   ├── rag/             # Ingesta y búsqueda
│   │   ├── config.py        # Configuración desde .env
│   │   ├── main.py          # Aplicación FastAPI
│   │   └── observability.py # Trazas
│   ├── data/docs/           # Documentación de ejemplo
│   └── tests/
└── frontend/
    └── src/
        ├── components/      # Conversación, progreso y tarjeta de aprobación
        ├── conversation.ts  # Estado del turno
        └── sse.ts           # Lectura de los eventos
```

## Limitaciones y próximos pasos

- **Uso local:** la API no tiene inicio de sesión, así que no debe exponerse a internet.
- **Datos de ejemplo:** en el nivel gratuito de Gemini, Google puede usar lo que se envía para mejorar sus productos. No uses información confidencial.
- **Groq:** está integrado, pero solo se ha probado con Gemini.
- **Próximos pasos:** inicio de sesión, PostgreSQL y una evaluación automática de las respuestas.

## Licencia

Publicado con la [licencia MIT](LICENSE). Creado por [angalvezc](https://github.com/angalvezc).
