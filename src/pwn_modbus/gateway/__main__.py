"""Entry point for the ICS gateway (Modbus <-> REST translation)."""

from __future__ import annotations

import uvicorn

from .. import config


def main() -> None:
    uvicorn.run(
        "pwn_modbus.gateway.api:app",
        host=config.GATEWAY_BIND,
        port=config.GATEWAY_PORT,
        log_level="info",
    )


if __name__ == "__main__":
    main()
