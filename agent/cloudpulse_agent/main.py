import logging
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

from cloudpulse_agent.client import AgentHTTPClient
from cloudpulse_agent.collector import SystemMetricsCollector
from cloudpulse_agent.config import AgentConfig, ConfigError, load_and_validate_config
from cloudpulse_agent.logger import configure_logging


def run_agent(
    config: AgentConfig,
    collector: SystemMetricsCollector,
    client: AgentHTTPClient,
    stop_event: threading.Event,
    max_cycles: int | None = None,
) -> None:
    """Run the metric collection and transmission loop until stop_event is set."""
    logger = logging.getLogger("cloudpulse_agent.main")
    logger.info(
        "Starting CloudPulse agent: target=%s interval=%.1fs disk_path=%s",
        config.ingest_url,
        config.collection_interval_seconds,
        config.disk_path,
    )

    collector.warm_up()
    cycles = 0

    try:
        while not stop_event.is_set():
            cycle_start = time.monotonic()
            payload = collector.collect()
            client.send_metrics(payload, stop_event=stop_event)

            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break

            elapsed = time.monotonic() - cycle_start
            sleep_for = max(0.0, config.collection_interval_seconds - elapsed)
            if stop_event.wait(sleep_for):
                break
    finally:
        client.close()
        logger.info("CloudPulse monitoring agent stopped cleanly.")


def main(env_file: str | Path | None = None) -> int:
    """Validate configuration, register signal handlers, and start monitoring."""
    try:
        config = load_and_validate_config(env_file=env_file)
    except ConfigError as exc:
        configure_logging()
        logging.getLogger("cloudpulse_agent.main").error("Configuration error: %s", exc)
        return 1

    logger = configure_logging(level=config.log_level, secret_token=config.agent_token)
    stop_event = threading.Event()

    def _handle_shutdown(signum: int, _frame: Any) -> None:
        if not stop_event.is_set():
            logger.info("Received shutdown signal (%s). Stopping gracefully...", signum)
            stop_event.set()

    signal.signal(signal.SIGINT, _handle_shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_shutdown)

    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id=config.machine_id,
        machine_id_file=config.machine_id_file,
    )
    client = AgentHTTPClient(config=config)

    try:
        run_agent(config=config, collector=collector, client=client, stop_event=stop_event)
    except KeyboardInterrupt:
        stop_event.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
