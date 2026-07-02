import json
import logging
import httpx
from datetime import datetime
from typing import List, Dict, Any, AsyncGenerator
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

def is_retryable_exception(exception: Exception) -> bool:
    if isinstance(exception, httpx.HTTPStatusError):
        status = exception.response.status_code
        return status == 429 or 500 <= status < 600
    return isinstance(exception, (httpx.ConnectError, httpx.TimeoutException, httpx.ReadTimeout))

class LichessClient:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.base_url = "https://lichess.org/api"
        self.headers = {
            "User-Agent": "Chesswrap-Backend/2.0 (contact: info@chesswrap.com)",
            "Accept": "application/x-ndjson"
        }

    @retry(
        retry=retry_if_exception(is_retryable_exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def verify_user(self, username: str) -> bool:
        """
        Verifies if a player exists on Lichess.
        """
        url = f"{self.base_url}/user/{username}"
        try:
            response = await self.client.get(url, headers={"User-Agent": self.headers["User-Agent"]})
            if response.status_code == 200:
                return True
            return False
        except Exception:
            return False

    async def stream_games_for_year(self, username: str, year: int) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Streams games played by a user in a specific calendar year from Lichess.
        Yields game dictionaries one-by-one to conserve server memory.
        """
        url = f"{self.base_url}/games/user/{username}"
        
        # Calculate timestamps in milliseconds
        start_dt = datetime(year, 1, 1, 0, 0, 0)
        end_dt = datetime(year, 12, 31, 23, 59, 59)
        
        params = {
            "since": int(start_dt.timestamp() * 1000),
            "until": int(end_dt.timestamp() * 1000),
            "opening": "true",
            "clocks": "true",
            "evals": "false",  # Stockfish evaluations are checked in Phase 2
            "moves": "true"
        }

        # Request streaming NDJSON response
        try:
            async with self.client.stream(
                "GET", url, params=params, headers=self.headers, timeout=60.0
            ) as response:
                if response.status_code == 404:
                    logger.warning(f"Lichess user {username} not found during game streaming.")
                    return
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if line.strip():
                        try:
                            game_data = json.loads(line)
                            yield game_data
                        except json.JSONDecodeError as je:
                            logger.error(f"Failed to parse Lichess NDJSON line: {je}")
                            continue
        except Exception as e:
            logger.error(f"Error streaming games from Lichess for {username}: {e}")
            raise e
