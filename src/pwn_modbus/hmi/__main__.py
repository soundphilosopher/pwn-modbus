"""Entry point for the HMI web dashboard."""

from __future__ import annotations

import uvicorn

from .. import config


def main() -> None:
    uvicorn.run(
        "pwn_modbus.hmi.app:app",
        host=config.HMI_BIND,
        port=config.HMI_PORT,
        log_level="info",
    )


if __name__ == "__main__":
    main()
