import logging
import httpx
import re
from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from app.components.wrapped.schemas import WrappedRequest, WrappedStatusResponse, WrappedResponse
from app.components.wrapped.crud import (
    get_wrapped_summary,
    create_processing_placeholder,
    update_wrapped_status,
    save_completed_wrapped
)
from app.integrations.chess_com import ChessComClient
from app.integrations.lichess import LichessClient
from app.components.wrapped.service import (
    parse_chess_com_games,
    parse_lichess_games,
    WrappedCalculator
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/wrapped", tags=["Wrapped"])

def sanitize_username(username: str) -> str:
    """
    Validates and sanitizes usernames to prevent injection attacks.
    Only allows letters, numbers, hyphens, and underscores.
    """
    sanitized = username.strip()
    if not re.match(r"^[a-zA-Z0-9_\-]+$", sanitized):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid username characters. Only alphanumeric, hyphens, and underscores allowed."
        )
    return sanitized

async def process_wrapped_data(username: str, platform: str, year: int, is_public: bool):
    """
    Background worker task that fetches raw game data from third-party APIs,
    calculates stats, and saves the final summary JSON into Supabase.
    """
    logger.info(f"Starting background wrapped generation for {username} ({platform}) for year {year}")
    try:
        # Create a dedicated HTTPX AsyncClient for the duration of this background task
        async with httpx.AsyncClient(timeout=30.0) as client:
            if platform == "chess_com":
                chess_client = ChessComClient(client)
                
                # 1. Verify user exists
                if not await chess_client.verify_user(username):
                    logger.warning(f"Chess.com user '{username}' could not be verified.")
                    update_wrapped_status(username, platform, year, "FAILED")
                    return
                
                # 2. Fetch games
                games_raw = await chess_client.fetch_games_for_year(username, year)
                games = parse_chess_com_games(games_raw, username)
                
            elif platform == "lichess":
                lichess_client = LichessClient(client)
                
                # 1. Verify user exists
                if not await lichess_client.verify_user(username):
                    logger.warning(f"Lichess user '{username}' could not be verified.")
                    update_wrapped_status(username, platform, year, "FAILED")
                    return
                
                # 2. Fetch games via stream
                games_raw = []
                async for game in lichess_client.stream_games_for_year(username, year):
                    games_raw.append(game)
                games = parse_lichess_games(games_raw, username)
                
            else:
                logger.error(f"Unsupported platform received: {platform}")
                update_wrapped_status(username, platform, year, "FAILED")
                return

        # Handle players who have no games played in target year
        if not games:
            logger.info(f"No games found for player {username} in {year}")
            update_wrapped_status(username, platform, year, "FAILED")
            return

        # 3. Calculate statistics
        calculator = WrappedCalculator(games, username)
        stats = calculator.generate()
        stats["is_public"] = is_public

        # 4. Save results to Supabase (sets status to COMPLETED)
        save_completed_wrapped(username, platform, year, stats)
        logger.info(f"Successfully generated and cached wrapped stats for {username} ({platform})")

    except Exception as e:
        logger.exception(f"Unexpected error processing wrapped data for {username}: {e}")
        update_wrapped_status(username, platform, year, "FAILED")

@router.post("/generate", status_code=status.HTTP_202_ACCEPTED, response_model=WrappedStatusResponse)
async def generate_wrapped(request: WrappedRequest, background_tasks: BackgroundTasks):
    """
    Submits a generation request.
    If cached and completed, returns instantly.
    If processing, returns active job.
    If absent/failed, schedules a background worker task.
    """
    # Sanitize inputs
    username = sanitize_username(request.username)
    platform = request.platform.lower()
    
    if platform not in ["chess_com", "lichess"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Platform must be either 'chess_com' or 'lichess'"
        )

    # Check database cache
    existing = get_wrapped_summary(username, platform, request.year)
    
    if existing:
        current_status = existing.get("status")
        if current_status == "COMPLETED":
            logger.info(f"Cache hit: returning completed profile for {username}")
            return {
                "username": username,
                "platform": platform,
                "year": request.year,
                "status": "COMPLETED"
            }
        elif current_status == "PROCESSING":
            logger.info(f"Concurrent lock hit: profile {username} is already processing")
            return {
                "username": username,
                "platform": platform,
                "year": request.year,
                "status": "PROCESSING"
            }

    # Lock table row by setting status to PROCESSING
    create_processing_placeholder(username, platform, request.year, request.is_public)
    
    # Spawn background worker thread
    background_tasks.add_task(
        process_wrapped_data,
        username,
        platform,
        request.year,
        request.is_public
    )

    return {
        "username": username,
        "platform": platform,
        "year": request.year,
        "status": "PROCESSING"
    }

@router.get("/{platform}/{username}/status", response_model=WrappedStatusResponse)
async def check_generation_status(platform: str, username: str, year: int = 2025):
    """
    Checks the active status of a user's wrapped generation job.
    """
    username_clean = sanitize_username(username)
    platform_clean = platform.lower()
    
    existing = get_wrapped_summary(username_clean, platform_clean, year)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No wrapped generation job found for {username} on {platform}"
        )
        
    return {
        "username": username_clean,
        "platform": platform_clean,
        "year": year,
        "status": existing.get("status", "FAILED")
    }

@router.get("/{platform}/{username}", response_model=WrappedResponse)
async def get_wrapped_results(platform: str, username: str, year: int = 2025):
    """
    Retrieves the completed statistics for a player.
    """
    username_clean = sanitize_username(username)
    platform_clean = platform.lower()
    
    existing = get_wrapped_summary(username_clean, platform_clean, year)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wrapped summary not found."
        )
        
    if existing.get("status") != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Wrapped stats are not ready. Current status: {existing.get('status')}"
        )
        
    return existing
