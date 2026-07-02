import asyncio
import httpx
import logging
from typing import List, Dict, Any
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

def is_retryable_exception(exception: Exception) -> bool:
    """
    Determines if an exception should trigger a retry attempt.
    Retries only on HTTP 429, server errors (5xx), timeouts, and connection errors.
    """
    if isinstance(exception, httpx.HTTPStatusError):
        status = exception.response.status_code
        return status == 429 or 500 <= status < 600
    return isinstance(exception, (httpx.ConnectError, httpx.TimeoutException, httpx.ReadTimeout))

class ChessComClient:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.base_url = "https://api.chess.com/pub"
        # Chess.com requires a valid User-Agent with contact details to avoid blocking
        self.headers = {
            "User-Agent": "Chesswrap-Backend/2.0 (contact: info@chesswrap.com)"
        }

    @retry(
        retry=retry_if_exception(is_retryable_exception),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def _get(self, url: str) -> dict:
        """
        Executes a GET request with resilience settings and automatic retries.
        """
        response = await self.client.get(url, headers=self.headers)
        response.raise_for_status()
        return response.json()

    async def verify_user(self, username: str) -> bool:
        """
        Verifies if a player exists on Chess.com.
        """
        url = f"{self.base_url}/player/{username}"
        try:
            await self._get(url)
            return True
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return False
            raise e
        except Exception:
            return False

    async def fetch_games_for_year(self, username: str, year: int) -> List[Dict[str, Any]]:
        """
        Concurrently fetches all games played by a user in a specific calendar year.
        Uses asyncio.gather to pull multiple months in parallel.
        """
        url = f"{self.base_url}/player/{username}/games/archives"
        try:
            archives_data = await self._get(url)
        except Exception as e:
            logger.error(f"Failed to fetch game archives for Chess.com user {username}: {e}")
            raise e

        archive_urls = archives_data.get("archives", [])
        if not archive_urls:
            return []

        # Filter archives matching the requested year
        # Archive URL format: https://api.chess.com/pub/player/{username}/games/{year}/{month}
        target_year_str = f"/games/{year}/"
        filtered_urls = [url for url in archive_urls if target_year_str in url]

        if not filtered_urls:
            return []

        # Fetch all months concurrently
        tasks = [self._get(url) for url in filtered_urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_games = []
        for url, result in zip(filtered_urls, results):
            if isinstance(result, Exception):
                logger.error(f"Failed to fetch archive {url}: {result}")
                # We raise the exception to let the orchestrator know fetch failed
                raise result
            games = result.get("games", [])
            all_games.extend(games)

        return all_games
