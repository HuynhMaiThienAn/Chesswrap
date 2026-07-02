from typing import Optional, Dict, Any
from app.core.supabase import supabase
import logging

logger = logging.getLogger(__name__)

TABLE_NAME = "user_wrapped_summaries"

def get_wrapped_summary(username: str, platform: str, year: int) -> Optional[Dict[str, Any]]:
    """
    Retrieves the cached summary row for a user if it exists.
    """
    try:
        # Case insensitive query on username
        response = supabase.table(TABLE_NAME)\
            .select("*")\
            .ilike("username", username)\
            .eq("platform", platform)\
            .eq("year", year)\
            .execute()
        
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
    except Exception as e:
        logger.error(f"Error querying Supabase for user {username} on {platform}: {e}")
        return None

def create_processing_placeholder(username: str, platform: str, year: int, is_public: bool) -> Dict[str, Any]:
    """
    Creates or updates a profile to 'PROCESSING' state to lock concurrent runs.
    Uses upsert to handle cases where a failed/completed run is being refreshed.
    """
    row = {
        "username": username.lower(), # Standardize username as lowercase in the DB
        "platform": platform,
        "year": year,
        "status": "PROCESSING",
        "is_public": is_public,
        # Reset counters to safe defaults
        "total_games": 0,
        "total_hours": 0.0,
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "win_rate": 0.0,
        "peak_elo": 0,
        "longest_win_streak": 0,
        "longest_loss_streak": 0,
        "longest_daily_streak": 0,
        "tournament_count": 0,
        "brilliant_moves_count": 0,
        "games_by_variant": [],
        "elo_history": [],
        "elo_change": {},
        "top_openings": [],
        "worst_openings": [],
        "impressive_matches": []
    }
    try:
        response = supabase.table(TABLE_NAME)\
            .upsert(row, on_conflict="username,platform,year")\
            .execute()
        return response.data[0]
    except Exception as e:
        logger.error(f"Error creating processing placeholder in Supabase for {username}: {e}")
        raise e

def update_wrapped_status(username: str, platform: str, year: int, status: str) -> None:
    """
    Updates the execution status of a profile (e.g. to FAILED).
    """
    try:
        supabase.table(TABLE_NAME)\
            .update({"status": status})\
            .ilike("username", username)\
            .eq("platform", platform)\
            .eq("year", year)\
            .execute()
    except Exception as e:
        logger.error(f"Error updating status to {status} for {username}: {e}")

def save_completed_wrapped(username: str, platform: str, year: int, stats: Dict[str, Any]) -> None:
    """
    Saves the final calculated metrics and marks the state as COMPLETED.
    """
    # Ensure standard identifying headers are attached
    stats["status"] = "COMPLETED"
    stats["username"] = username.lower()
    stats["platform"] = platform
    stats["year"] = year

    try:
        supabase.table(TABLE_NAME)\
            .upsert(stats, on_conflict="username,platform,year")\
            .execute()
    except Exception as e:
        logger.error(f"Error saving completed wrapped metrics for {username}: {e}")
        raise e
