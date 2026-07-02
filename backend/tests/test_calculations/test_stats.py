import pytest
from app.components.wrapped.service import StandardGame, WrappedCalculator

# Define a set of standard mock games to reuse in calculations
def create_mock_game(
    timestamp: int,
    variant: str = "blitz",
    player_rating: int = 1500,
    opponent_rating: int = 1500,
    opponent_name: str = "opponent",
    outcome: str = "win",
    opening: str = "Ruy Lopez",
    moves: int = 20,
    url: str = "http://example.com"
) -> StandardGame:
    return StandardGame(
        timestamp=timestamp,
        variant=variant,
        player_rating=player_rating,
        opponent_rating=opponent_rating,
        opponent_name=opponent_name,
        outcome=outcome,
        opening=opening,
        moves_count=moves,
        url=url
    )

def test_win_rate_and_game_counters():
    # 5 games: 3 wins, 1 loss, 1 draw
    games = [
        create_mock_game(1704067200, outcome="win"),
        create_mock_game(1704153600, outcome="win"),
        create_mock_game(1704240000, outcome="loss"),
        create_mock_game(1704326400, outcome="draw"),
        create_mock_game(1704412800, outcome="win"),
    ]
    calc = WrappedCalculator(games, "test_user")
    stats = calc.generate()
    
    assert stats["total_games"] == 5
    assert stats["wins"] == 3
    assert stats["losses"] == 1
    assert stats["draws"] == 1
    assert stats["win_rate"] == 60.00 # 3 / 5 * 100

def test_streak_calculations():
    # Win streak of 3, loss streak of 2, daily play streak of 3 (dates: 2024-01-01, 2024-01-02, 2024-01-03)
    # Day 1: 1704067200 (2024-01-01)
    # Day 2: 1704153600 (2024-01-02)
    # Day 3: 1704240000 (2024-01-03)
    # Day 5: 1704412800 (2024-01-05) - Breaks streak!
    games = [
        create_mock_game(1704067200, outcome="win"),
        create_mock_game(1704067500, outcome="win"),
        create_mock_game(1704153600, outcome="win"), # Streak = 3 wins
        create_mock_game(1704240000, outcome="loss"),
        create_mock_game(1704240500, outcome="loss"), # Streak = 2 losses
        create_mock_game(1704412800, outcome="win"),
    ]
    calc = WrappedCalculator(games, "test_user")
    stats = calc.generate()
    
    assert stats["longest_win_streak"] == 3
    assert stats["longest_loss_streak"] == 2
    assert stats["longest_daily_streak"] == 3 # Jan 1, Jan 2, Jan 3 consecutive

def test_opening_grouping_and_win_rates():
    # Needs at least 4 games of a specific opening to rank
    games = [
        create_mock_game(1704067200, opening="Caro-Kann Defense", outcome="win"),
        create_mock_game(1704067300, opening="Caro-Kann Defense", outcome="win"),
        create_mock_game(1704067400, opening="Caro-Kann Defense", outcome="loss"),
        create_mock_game(1704067500, opening="Caro-Kann Defense", outcome="win"), # 3 wins, 1 loss (75%)
        
        create_mock_game(1704067600, opening="Sicilian Defense", outcome="loss"),
        create_mock_game(1704067700, opening="Sicilian Defense", outcome="loss"),
        create_mock_game(1704067800, opening="Sicilian Defense", outcome="draw"),
        create_mock_game(1704067900, opening="Sicilian Defense", outcome="loss"), # 0 wins, 3 losses, 1 draw (0%)
    ]
    calc = WrappedCalculator(games, "test_user")
    stats = calc.generate()
    
    # Verify Caro-Kann is top opening
    assert len(stats["top_openings"]) > 0
    assert stats["top_openings"][0]["opening"] == "Caro-Kann Defense"
    assert stats["top_openings"][0]["win_rate"] == 75.0
    
    # Verify Sicilian is worst opening
    assert len(stats["worst_openings"]) > 0
    assert stats["worst_openings"][0]["opening"] == "Sicilian Defense"
    assert stats["worst_openings"][0]["win_rate"] == 0.0

def test_upset_detection():
    # Upset game should be won against highest rating difference
    games = [
        # Win against ELO 1500 -> Diff 0
        create_mock_game(1704067200, player_rating=1500, opponent_rating=1500, opponent_name="OppA", outcome="win"),
        # Loss against ELO 1800 -> Ignored (Not a win)
        create_mock_game(1704067300, player_rating=1500, opponent_rating=1800, opponent_name="OppB", outcome="loss"),
        # Win against ELO 1700 -> Diff +200 (The Upset!)
        create_mock_game(1704067400, player_rating=1500, opponent_rating=1700, opponent_name="OppC", outcome="win"),
        # Win against ELO 1550 -> Diff +50
        create_mock_game(1704067500, player_rating=1500, opponent_rating=1550, opponent_name="OppD", outcome="win"),
    ]
    calc = WrappedCalculator(games, "test_user")
    stats = calc.generate()
    
    upset_match = next((m for m in stats["impressive_matches"] if m["type"] == "biggest_upset"), None)
    assert upset_match is not None
    assert upset_match["opponent"] == "OppC"
    assert upset_match["opponent_rating"] == 1700

def test_persona_classification():
    # Test "The Machine" (large volume of games)
    games_large = [create_mock_game(1704067200 + i, outcome="win") for i in range(3005)]
    calc_machine = WrappedCalculator(games_large, "test_user")
    stats_machine = calc_machine.generate()
    assert stats_machine["archetype"] == "The Machine"
    assert stats_machine["rarity_tier"] == "LEGENDARY"
    
    # Test "The Sniper" (high win streak)
    games_sniper = [create_mock_game(1704067200 + (i*10), outcome="win") for i in range(13)]
    calc_sniper = WrappedCalculator(games_sniper, "test_user")
    stats_sniper = calc_sniper.generate()
    assert stats_sniper["archetype"] == "The Sniper"
    assert stats_sniper["rarity_tier"] == "EPIC"
