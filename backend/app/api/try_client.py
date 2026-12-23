"""Send a message to the running API and show its events as they arrive.

python -m app.api.try_client "¿Qué tickets hay pendientes?" [--thread NAME] [--url URL]
"""

import argparse
import json
import sys

import httpx2


def follow(client: httpx2.Client, path: str, body: dict) -> dict | None:
    """Print the events of a turn. Returns the proposal, if it ends with one."""
    proposal = None
    with client.stream("POST", path, json=body) as response:
        if response.is_error:
            response.read()
            sys.exit(f"Error {response.status_code}: {response.text}")
        event = ""
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
                print(f"{event}: {json.dumps(data, ensure_ascii=False)}", flush=True)
                if event == "proposal":
                    proposal = data
    return proposal


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba la API de OpsCopilot.")
    parser.add_argument("message")
    parser.add_argument("--thread", default="api")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")
    path = f"/api/threads/{args.thread}"
    # Without a read limit: a turn may wait for the model quota.
    with httpx2.Client(base_url=args.url, timeout=httpx2.Timeout(10, read=None)) as client:
        try:
            proposal = follow(client, f"{path}/messages", {"text": args.message})
            if proposal:
                approved = input("¿Aprobar? [s/N] ").strip().lower() in {"s", "si", "sí"}
                body = {"proposal_id": proposal["id"], "approved": approved}
                follow(client, f"{path}/approval", body)
        except httpx2.ConnectError:
            sys.exit(f"No hay ningún servidor en {args.url}. ¿Has arrancado uvicorn?")


if __name__ == "__main__":
    main()
