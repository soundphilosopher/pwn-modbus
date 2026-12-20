# One image for every component; Compose overrides the command per service.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Install dependencies first (better layer caching), then the project itself.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN uv sync --no-dev

ENV PATH="/app/.venv/bin:$PATH"

# Default command just prints the available console scripts.
CMD ["python", "-c", "print('pwn-modbus image. Run one of: pwn-plc, pwn-heatpump, pwn-meter, pwn-mvhr, pwn-vfd, pwn-ups, pwn-evcharger, pwn-gateway, pwn-hmi, pwn-attacker, pwn-attacker-web')"]
