import logging
import random
import threading
from dataclasses import dataclass
from typing import Any

import httpx

from cloudpulse_agent.config import AgentConfig

logger = logging.getLogger("cloudpulse_agent.client")

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class SubmissionResult:
    """Outcome of submitting a telemetry snapshot to CloudPulse."""

    success: bool
    status_code: int | None
    retryable: bool
    detail: str


class AgentHTTPClient:
    """Outbound HTTPS/HTTP client with Bearer auth and exponential backoff retries."""

    def __init__(
        self,
        config: AgentConfig,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=config.http_timeout_seconds)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _compute_backoff(self, attempt: int) -> float:
        base_delay = self._config.retry_base_seconds * (2**attempt)
        jitter = random.uniform(0.0, 0.25 * base_delay)
        return min(60.0, base_delay + jitter)

    def _extract_error_detail(self, response: httpx.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict) and "detail" in body:
                return str(body["detail"])
        except ValueError:
            pass
        return response.text[:200] if response.text else f"HTTP {response.status_code}"

    def send_metrics(
        self,
        payload: dict[str, Any],
        stop_event: threading.Event,
    ) -> SubmissionResult:
        """Send telemetry payload, retrying transient failures with exponential backoff."""
        headers = {
            "Authorization": f"Bearer {self._config.agent_token}",
            "Content-Type": "application/json",
        }
        max_attempts = 1 + self._config.max_retries

        for attempt in range(max_attempts):
            if stop_event.is_set():
                return SubmissionResult(
                    success=False,
                    status_code=None,
                    retryable=False,
                    detail="Shutdown requested before transmission.",
                )

            try:
                response = self._client.post(
                    self._config.ingest_url,
                    json=payload,
                    headers=headers,
                )
            except httpx.TimeoutException as exc:
                detail = f"Request timed out ({type(exc).__name__})."
                if attempt < max_attempts - 1:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "Backend timeout (%s). Retrying in %.1fs (attempt %d/%d)...",
                        detail,
                        delay,
                        attempt + 1,
                        max_attempts,
                    )
                    if stop_event.wait(delay):
                        return SubmissionResult(False, None, False, "Shutdown during retry wait.")
                    continue
                logger.error("Backend unreachable after %d attempts: %s", max_attempts, detail)
                return SubmissionResult(False, None, True, detail)
            except httpx.RequestError as exc:
                detail = f"Connection error ({type(exc).__name__})."
                if attempt < max_attempts - 1:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "Backend unreachable (%s). Retrying in %.1fs (attempt %d/%d)...",
                        detail,
                        delay,
                        attempt + 1,
                        max_attempts,
                    )
                    if stop_event.wait(delay):
                        return SubmissionResult(False, None, False, "Shutdown during retry wait.")
                    continue
                logger.error("Backend unreachable after %d attempts: %s", max_attempts, detail)
                return SubmissionResult(False, None, True, detail)

            if 200 <= response.status_code < 300:
                try:
                    data = response.json()
                    logger.info(
                        "Metrics accepted: machine_id=%s cpu=%.1f%% ram=%.1f%% disk=%.1f%% "
                        "alerts_triggered=%s alerts_resolved=%s",
                        data.get("machine_id"),
                        payload["cpu_percent"],
                        payload["ram_percent"],
                        payload["disk_percent"],
                        data.get("alerts_triggered", 0),
                        data.get("alerts_resolved", 0),
                    )
                except ValueError:
                    logger.info("Metrics accepted (HTTP %d).", response.status_code)
                return SubmissionResult(True, response.status_code, False, "accepted")

            detail = self._extract_error_detail(response)

            if response.status_code in (401, 403):
                logger.error(
                    "Authentication/authorization failed (HTTP %d): %s. "
                    "Verify CLOUDPULSE_AGENT_TOKEN and CLOUDPULSE_MACHINE_ID.",
                    response.status_code,
                    detail,
                )
                return SubmissionResult(False, response.status_code, False, detail)

            if response.status_code in RETRYABLE_STATUS_CODES:
                if attempt < max_attempts - 1:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "Transient backend error HTTP %d (%s). Retrying in %.1fs "
                        "(attempt %d/%d)...",
                        response.status_code,
                        detail,
                        delay,
                        attempt + 1,
                        max_attempts,
                    )
                    if stop_event.wait(delay):
                        return SubmissionResult(False, None, False, "Shutdown during retry wait.")
                    continue
                logger.error(
                    "Backend returned HTTP %d after %d attempts: %s",
                    response.status_code,
                    max_attempts,
                    detail,
                )
                return SubmissionResult(False, response.status_code, True, detail)

            logger.error(
                "Backend rejected metrics payload (HTTP %d): %s",
                response.status_code,
                detail,
            )
            return SubmissionResult(False, response.status_code, False, detail)

        return SubmissionResult(False, None, True, "Exhausted retry attempts.")
