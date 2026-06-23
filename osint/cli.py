"""os-int command-line interface (Typer).

``serve`` runs the interview server under uvicorn; ``doctor`` checks that Ollama
is reachable and the required models are present. Heavy backends never import
here — only ``serve`` actually loads them, at runtime.
"""
from __future__ import annotations

import logging

import typer

from osint import config

logger = logging.getLogger("osint.cli")

app = typer.Typer(add_completion=False, help="Local voice interview bot built on osvoice.")


@app.command()
def serve(
    host: str = typer.Option(config.DEFAULT_HOST, help="Bind host."),
    port: int = typer.Option(config.DEFAULT_PORT, help="Bind port."),
    metrics: bool = typer.Option(False, help="Log per-turn latency metrics."),
) -> None:
    """Run the interview server (resume upload -> voice interview -> grade)."""
    import uvicorn

    from osint.server.app import build_server

    if metrics:
        logging.getLogger("osint").setLevel(logging.INFO)
        logging.getLogger("osvoice").setLevel(logging.INFO)
    typer.echo(
        f"os-int serving on http://{host}:{port}  "
        f"(live={config.LIVE_MODEL} heavy={config.HEAVY_MODEL})"
    )
    uvicorn.run(build_server(metrics=metrics), host=host, port=port)


@app.command()
def doctor() -> None:
    """Check Ollama connectivity and that the required models are pulled."""
    typer.echo("os-int doctor")
    typer.echo("-" * 40)
    typer.echo(f"live model:  {config.LIVE_MODEL}")
    typer.echo(f"heavy model: {config.HEAVY_MODEL}")
    try:
        import httpx

        resp = httpx.get(f"{config.OLLAMA_HOST}/api/tags", timeout=3.0)
        resp.raise_for_status()
        names = {m.get("name", "") for m in resp.json().get("models", [])}
        typer.echo(f"[ok]   Ollama reachable ({len(names)} model(s))")
        for model in (config.LIVE_MODEL, config.HEAVY_MODEL):
            mark = "ok  " if model in names else "MISS"
            typer.echo(f"[{mark}] model {model}")
    except Exception as exc:  # noqa: BLE001 - daemon may be down
        typer.echo(f"[warn] Ollama not reachable at {config.OLLAMA_HOST}: {exc}")
    typer.echo(
        "[note] STT/TTS run on-device (MLX). Microphone access is granted by the "
        "browser/OS."
    )


def main() -> None:
    """Console-script entry point (``osint = osint.cli:main``)."""
    app()


if __name__ == "__main__":
    main()
