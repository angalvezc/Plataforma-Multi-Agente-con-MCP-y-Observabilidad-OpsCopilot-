# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## OpsCopilot — Plataforma Multi-Agente con MCP y Observabilidad

**Estado:** fases 1 a 3 implementadas (configuración, base de datos, seed, RAG, servidor MCP con `search_docs`, `query_incidents`, `query_tickets`, `create_ticket` y `update_ticket`, y grafo de agentes con chat en terminal). El grafo está probado con `gemini-3.5-flash-lite` real, pero no con Groq. Falta la fase 4 (API con FastAPI y SSE): `main.py`, `observability.py` y `frontend/` aún no existen. Actualizar esta línea al avanzar.

## Comandos
El entorno virtual está **fuera del repo**, en `~\.venvs\opscopilot`: la ruta del proyecto es muy larga para el límite de 260 caracteres de Windows y OneDrive sincronizaría el entorno. Desde `backend/`, en PowerShell y con el entorno activado (`& "$HOME\.venvs\opscopilot\Scripts\Activate.ps1"`):

```powershell
python -m pip install -r requirements.txt
python -m app.db.seed                 # --reset borra y recrea los datos
python -m app.rag.ingest              # reconstruye el índice; la primera vez descarga el modelo
python -m app.mcp_server.try_client   # arranca el servidor MCP por stdio y prueba las tools de lectura
python -m app.agents.chat             # chat con los agentes; necesita GEMINI_API_KEY o GROQ_API_KEY en .env
python -m pytest
python -m pytest tests/test_mcp_server.py::test_query_incidents_combines_filters
python -m ruff check .
python -m ruff format .
```

## Idioma y comunicación
- Responde siempre en **español**.
- Explica las decisiones técnicas de forma clara y concisa en español (es un proyecto de portafolio y aprendizaje).
- Mantén nombres de variables, funciones, clases y código en **inglés**. Los textos de la interfaz de usuario (UI) y la documentación en `README.md` pueden ir en español.

## Objetivo del proyecto
Construir un asistente inteligente de operaciones técnicas que coordine subagentes especializados mediante un grafo de estados (**LangGraph**) y un servidor **MCP (Model Context Protocol)** propio. Debe consultar documentación técnica (RAG), inspeccionar incidencias en base de datos y crear/actualizar tickets de soporte con aprobación humana (*human-in-the-loop*), enviando trazas de observabilidad.

## Restricciones de entorno y presupuesto (MUY IMPORTANTE)
- **Presupuesto:** 100% gratuito. No usar servicios de pago.
- **Hardware del desarrollador:** 16 GB RAM, GTX 1650 Ti (4 GB VRAM).
- **LLM:** Usar **Gemini** (API gratuita de Google AI Studio) por defecto para *tool calling* y razonamiento. El proveedor debe ser configurable en `config.py` para poder cambiar a **Groq** si se alcanzan los límites gratuitos. **NO** descargar ni ejecutar LLMs grandes en local.
- **Embeddings:** Locales y ligeros (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`). Se eligió frente a `all-MiniLM-L6-v2` porque la documentación está en español: 15 de 16 preguntas de prueba con el documento correcto en primer lugar, frente a 10. Solo lee 128 tokens por fragmento; de ahí el límite `MAX_CHUNK_CHARS`.
- **Base de datos:** SQLite para desarrollo local (con SQLAlchemy para facilitar migrar a PostgreSQL luego) + **ChromaDB** persistente en disco.
- **Observabilidad:** **Arize Phoenix** en local, instalado vía `pip`.
- **Ejecución:** Priorizar ejecución nativa en terminales locales durante el desarrollo (evitar levantar múltiples contenedores Docker al mismo tiempo). Incluir `Dockerfile` / `docker-compose.yml` solo al final para empaquetado.

## Stack Tecnológico
- **Backend & Agentes:** Python 3.11+, FastAPI, LangGraph, SDK oficial de MCP (`mcp`), Pydantic v2, SQLAlchemy.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS.
- **Pruebas:** `pytest`.

## Arquitectura / Estructura de carpetas esperada
La raíz del árbol es la raíz de este repositorio: `backend/` y `frontend/` van directamente en ella, sin crear una subcarpeta `ops-copilot/`.

```text
./
├── CLAUDE.md
├── README.md
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI + endpoints SSE
│   │   ├── config.py            # Variables de entorno (Pydantic Settings)
│   │   ├── db/                  # Modelos SQLAlchemy y seed de incidentes/tickets
│   │   ├── rag/                 # Ingesta de PDF/MD y búsqueda en ChromaDB
│   │   ├── mcp_server/          # Servidor MCP con tools tipadas
│   │   ├── agents/              # Grafo LangGraph (orquestador + subagentes + HITL)
│   │   └── observability.py     # Trazas a Phoenix
│   ├── data/                    # Docs de ejemplo y persistencia local
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
└── frontend/                    # React + TS + Vite
```

## Reglas de arquitectura
- El SDK de MCP instalado es la **v2**: se usa `MCPServer` y `mcp.Client`, no el `FastMCP` de la v1 que aparece en muchos ejemplos.
- El servidor MCP usa stdio: nada de lo que ejecute puede escribir en stdout (`print`), porque corrompe el protocolo.
- El índice de ChromaDB no se actualiza solo: tras cambiar `data/docs/`, `chunking.py` o el modelo hay que ejecutar `app.rag.ingest`. Hay una colección por modelo de embeddings.
- El primer `search_docs` de cada proceso tarda varios segundos porque carga PyTorch; el cliente MCP necesita un timeout amplio.
- Las pruebas sustituyen `embeddings.embed` por una versión falsa, así que no miden la calidad de la búsqueda.
- `create_ticket` y `update_ticket` escriben de inmediato y no piden aprobación por sí mismos; la aprobación corresponde al grafo.
- Flujo del grafo (`agents/graph.py`): el orquestador elige en cada paso un agente de lectura (`incidents_agent`, `docs_agent`, `tickets_agent`), que vuelve al orquestador; un redactor (`draft_ticket`, `draft_update`), que pasa a `approval` (`interrupt`); o `responder`. Solo desde `approval` se llega a `apply_proposal`, el único nodo que escribe.
- Antes de `draft_update`, el grafo obliga a pasar por `tickets_agent`: sin esa consulta, el modelo confundía el id del ticket con el del incidente. Los valores actuales que ve el usuario salen de la base de datos, no del modelo.
- Al reanudar, LangGraph vuelve a ejecutar el nodo `approval` desde el principio: no debe tener efectos secundarios antes del `interrupt`.
- En el estado, solo `messages` dura toda la conversación; `new_turn()` reinicia lo demás en cada mensaje y descarta una propuesta pendiente.
- Todas las llamadas al LLM pasan por `ModelPool` (`agents/model_pool.py`): cuenta las llamadas por minuto de cada modelo y, ante un error temporal (429, 5xx, conexión), usa el siguiente y aparta 5 minutos al que falló. Por eso los clientes se crean sin reintentos propios.
- `ModelPool` solo ofrece `bind_tools`, `with_structured_output` y `ainvoke`; no es un `BaseChatModel`.
- `agents/toolbox.py` sustituye a `langchain-mcp-adapters`, que exige la v1 del SDK de MCP.
- Los agentes acceden a la base de datos y al RAG **solo mediante tools MCP**; `agents/` no importa `db/` ni `rag/`.
- Crear o actualizar tickets pasa siempre por un `interrupt` de LangGraph (aprobación humana). Requiere un checkpointer persistente para reanudar el grafo tras la aprobación.
- El frontend recibe el progreso y las solicitudes de aprobación por SSE, y envía la respuesta del usuario a un endpoint aparte.
