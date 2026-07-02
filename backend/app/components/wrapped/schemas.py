from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class WrappedRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    platform: str = Field(..., description="'chess_com' or 'lichess'")
    year: int = Field(default=2025, ge=2000, le=2100)
    is_public: bool = Field(default=True)

class WrappedStatusResponse(BaseModel):
    username: str
    platform: str
    year: int
    status: str  # "PROCESSING", "COMPLETED", "FAILED"

class WrappedResponse(BaseModel):
    id: Optional[str] = None
    username: str
    platform: str
    year: int
    status: str
    is_public: bool
    archetype: Optional[str] = None
    rarity_tier: Optional[str] = None
    
    total_games: int
    total_hours: float
    wins: int
    losses: int
    draws: int
    win_rate: float
    peak_elo: int
    longest_win_streak: int
    longest_loss_streak: int
    longest_daily_streak: int
    tournament_count: int
    brilliant_moves_count: int
    
    games_by_variant: List[Dict[str, Any]] = []
    elo_history: List[Dict[str, Any]] = []
    elo_change: Dict[str, Any] = {}
    longest_game: Optional[Dict[str, Any]] = None
    top_openings: List[Dict[str, Any]] = []
    worst_openings: List[Dict[str, Any]] = []
    impressive_matches: List[Dict[str, Any]] = []
    
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
