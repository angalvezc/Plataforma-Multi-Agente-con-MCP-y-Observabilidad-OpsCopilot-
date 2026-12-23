# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## OpsCopilot — Plataforma Multi-Agente con MCP y Observabilidad

**Estado:** fase 1 completada (configuración, base de datos, seed y servidor MCP con `search_docs`, `query_incidents` y `create_ticket`). `search_docs` es un stub. `rag/` y `agents/` están vacíos; `main.py`, `observability.py` y `frontend/` aún no existen. Actualizar esta línea al avanzar.

## Comandos
El entorno virtual está **fuera del repo**, en `~\.venvs\opscopilot`: la ruta del proyecto es muy larga para el límite de 260 caracteres de Windows y OneDrive sincronizaría el entorno. Desde `backend/`, en PowerShell y con el entorno activado (`& "$HOME\.venvs\opscopilot\Scripts\Activate.ps1"`):

```powershell
python -m pip install -r requirements.txt
python -m app.db.seed                 # --reset borra y recrea los datos
python -m app.mcp_server.try_client   # arranca el servidor MCP por stdio y prueba las tools de lectura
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
- **Embeddings:** Locales y ligeros (`sentence-transformers/all-MiniLM-L6-v2`).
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
- `create_ticket` escribe de inmediato y no pide aprobación por sí mismo; la aprobación corresponde al grafo.
- Los agentes acceden a la base de datos y al RAG **solo mediante tools MCP**; `agents/` no importa `db/` ni `rag/`.
- Crear o actualizar tickets pasa siempre por un `interrupt` de LangGraph (aprobación humana). Requiere un checkpointer persistente para reanudar el grafo tras la aprobación.
- El frontend recibe el progreso y las solicitudes de aprobación por SSE, y envía la respuesta del usuario a un endpoint aparte.
