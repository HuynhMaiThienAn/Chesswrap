import pytest
from unittest.mock import MagicMock

def test_generate_wrapped_sanitization(client):
    # Invalid characters in username should trigger 400 Bad Request
    response = client.post(
        "/api/v1/wrapped/generate",
        json={"username": "invalid;drop table;", "platform": "chess_com", "year": 2025}
    )
    assert response.status_code == 400
    assert "Invalid username" in response.json()["detail"]

def test_generate_wrapped_invalid_platform(client):
    # Unsupported platform should trigger 400 Bad Request
    response = client.post(
        "/api/v1/wrapped/generate",
        json={"username": "hikaru", "platform": "checker_com", "year": 2025}
    )
    assert response.status_code == 400
    assert "Platform must be" in response.json()["detail"]

def test_generate_wrapped_cache_hit_completed(client, mock_db):
    # Mock DB return value for a completed profile cache hit
    mock_db.execute.return_value = MagicMock(data=[{
        "username": "hikaru",
        "platform": "chess_com",
        "year": 2025,
        "status": "COMPLETED"
    }])
    
    response = client.post(
        "/api/v1/wrapped/generate",
        json={"username": "hikaru", "platform": "chess_com", "year": 2025}
    )
    
    assert response.status_code == 202
    # Should bypass task submission and directly say COMPLETED
    assert response.json()["status"] == "COMPLETED"

def test_generate_wrapped_cache_hit_processing(client, mock_db):
    # Mock DB return value for a profile already being processed (locks concurrency)
    mock_db.execute.return_value = MagicMock(data=[{
        "username": "hikaru",
        "platform": "chess_com",
        "year": 2025,
        "status": "PROCESSING"
    }])
    
    response = client.post(
        "/api/v1/wrapped/generate",
        json={"username": "hikaru", "platform": "chess_com", "year": 2025}
    )
    
    assert response.status_code == 202
    assert response.json()["status"] == "PROCESSING"

def test_get_wrapped_not_found(client, mock_db):
    # If the profile doesn't exist in the database, return 404
    mock_db.execute.return_value = MagicMock(data=[])
    
    response = client.get("/api/v1/wrapped/chess_com/hikaru?year=2025")
    assert response.status_code == 404

def test_get_wrapped_not_ready(client, mock_db):
    # If the profile exists but status is PROCESSING, return 400
    mock_db.execute.return_value = MagicMock(data=[{
        "username": "hikaru",
        "platform": "chess_com",
        "year": 2025,
        "status": "PROCESSING"
    }])
    
    response = client.get("/api/v1/wrapped/chess_com/hikaru?year=2025")
    assert response.status_code == 400
    assert "Wrapped stats are not ready" in response.json()["detail"]

def test_get_wrapped_completed_success(client, mock_db):
    # Standard successfully calculated profile payload
    mock_db.execute.return_value = MagicMock(data=[{
        "username": "hikaru",
        "platform": "chess_com",
        "year": 2025,
        "status": "COMPLETED",
        "is_public": True,
        "archetype": "The Sniper",
        "rarity_tier": "EPIC",
        "total_games": 100,
        "total_hours": 12.5,
        "wins": 60,
        "losses": 30,
        "draws": 10,
        "win_rate": 60.0,
        "peak_elo": 2100,
        "longest_win_streak": 8,
        "longest_loss_streak": 3,
        "longest_daily_streak": 5,
        "tournament_count": 0,
        "brilliant_moves_count": 0,
        "games_by_variant": [],
        "elo_history": [],
        "elo_change": {},
        "longest_game": {},
        "top_openings": [],
        "worst_openings": [],
        "impressive_matches": []
    }])
    
    response = client.get("/api/v1/wrapped/chess_com/hikaru?year=2025")
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "hikaru"
    assert data["archetype"] == "The Sniper"
    assert data["total_games"] == 100
    assert data["win_rate"] == 60.0
