import re
import logging
from datetime import datetime
from typing import List, Dict, Any, Tuple
from collections import defaultdict

logger = logging.getLogger(__name__)

# Standardized game object to keep the calculation logic platform-agnostic
class StandardGame:
    def __init__(
        self,
        timestamp: int,
        variant: str,
        player_rating: int,
        opponent_rating: int,
        opponent_name: str,
        outcome: str,  # "win", "loss", "draw"
        opening: str,
        moves_count: int,
        url: str
    ):
        self.timestamp = timestamp
        self.date_str = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")
        self.variant = variant
        self.player_rating = player_rating
        self.opponent_rating = opponent_rating
        self.opponent_name = opponent_name
        self.outcome = outcome
        self.opening = opening
        self.moves_count = moves_count
        self.url = url

def extract_chess_com_opening(pgn: str) -> str:
    """
    Extracts the Opening name from a Chess.com PGN string using a fast regex.
    """
    if not pgn:
        return "Unknown Opening"
    # Matches [Opening "Caro-Kann Defense"]
    match = re.search(r'\[Opening "([^"]+)"\]', pgn)
    if match:
        name = match.group(1)
        # Clean up Chess.com specific details like sub-variations for grouping
        return name.split(":")[0].strip()
    return "Unknown Opening"

def parse_chess_com_games(games_raw: List[Dict[str, Any]], username: str) -> List[StandardGame]:
    """
    Parses raw Chess.com monthly game JSONs into standardized games.
    """
    standard_games = []
    user_lower = username.lower()
    
    for g in games_raw:
        # Verify basic headers
        if "white" not in g or "black" not in g:
            continue
            
        white_player = g["white"]
        black_player = g["black"]
        
        is_white = white_player.get("username", "").lower() == user_lower
        player = white_player if is_white else black_player
        opponent = black_player if is_white else white_player
        
        # Exclude bot matches if username contains 'bot'
        opp_name = opponent.get("username", "")
        if "bot" in opp_name.lower():
            continue
            
        # Determine outcome
        result = player.get("result", "")
        if result == "win":
            outcome = "win"
        elif result in ["draw", "stalemate", "insufficient", "threefoldrepetition", "50move", "timevsinsufficient"]:
            outcome = "draw"
        else:
            outcome = "loss"
            
        # Extract opening
        opening = extract_chess_com_opening(g.get("pgn", ""))
        
        # Count moves
        pgn = g.get("pgn", "")
        moves_count = len(re.findall(r'\b\d+\.+\s', pgn))
        
        standard_games.append(StandardGame(
            timestamp=g.get("end_time", int(datetime.now().timestamp())),
            variant=g.get("time_class", "blitz"),
            player_rating=player.get("rating", 1200),
            opponent_rating=opponent.get("rating", 1200),
            opponent_name=opp_name,
            outcome=outcome,
            opening=opening,
            moves_count=moves_count,
            url=g.get("url", "")
        ))
        
    return standard_games

def parse_lichess_games(games_raw: List[Dict[str, Any]], username: str) -> List[StandardGame]:
    """
    Parses Lichess game JSONs (NDJSON lines) into standardized games.
    """
    standard_games = []
    user_lower = username.lower()
    
    for g in games_raw:
        players = g.get("players", {})
        white_player = players.get("white", {})
        black_player = players.get("black", {})
        
        is_white = white_player.get("user", {}).get("name", "").lower() == user_lower
        player = white_player if is_white else black_player
        opponent = black_player if is_white else white_player
        
        opp_name = opponent.get("user", {}).get("name", "Unknown Opponent")
        if "bot" in opp_name.lower():
            continue
            
        # Determine outcome
        winner = g.get("winner", None)
        if winner is None:
            outcome = "draw"
        elif (winner == "white" and is_white) or (winner == "black" and not is_white):
            outcome = "win"
        else:
            outcome = "loss"
            
        # Extract opening
        opening_data = g.get("opening", {})
        opening = opening_data.get("name", "Unknown Opening").split(":")[0].strip()
        
        # Count moves
        moves_str = g.get("moves", "")
        moves_count = len(moves_str.split()) // 2 if moves_str else 0
        
        # Calculate timestamp from milliseconds
        created_at_ms = g.get("createdAt", int(datetime.now().timestamp() * 1000))
        timestamp = int(created_at_ms / 1000)
        
        standard_games.append(StandardGame(
            timestamp=timestamp,
            variant=g.get("speed", "blitz"),
            player_rating=player.get("rating", 1200),
            opponent_rating=opponent.get("rating", 1200),
            opponent_name=opp_name,
            outcome=outcome,
            opening=opening,
            moves_count=moves_count,
            url=f"https://lichess.org/{g.get('id', '')}"
        ))
        
    return standard_games

class WrappedCalculator:
    def __init__(self, games: List[StandardGame], username: str):
        # Sort games chronologically
        self.games = sorted(games, key=lambda x: x.timestamp)
        self.username = username
        self.summary = {}

    def calculate_duration(self) -> float:
        """
        Estimates total hours played based on standard game time control configurations.
        """
        duration_map = {
            "bullet": 2.0 / 60.0,       # 2 mins
            "blitz": 7.0 / 60.0,        # 7 mins
            "rapid": 20.0 / 60.0,       # 20 mins
            "classical": 45.0 / 60.0,   # 45 mins
            "daily": 15.0 / 60.0,       # 15 mins (estimating cumulative thinking time)
        }
        total_hours = sum(duration_map.get(g.variant, 5.0 / 60.0) for g in self.games)
        return round(total_hours, 1)

    def calculate_streaks(self) -> Tuple[int, int, int]:
        """
        Calculates the longest win streak, loss streak, and daily play streak.
        """
        max_win_streak = 0
        current_win_streak = 0
        max_loss_streak = 0
        current_loss_streak = 0
        
        for g in self.games:
            if g.outcome == "win":
                current_win_streak += 1
                max_win_streak = max(max_win_streak, current_win_streak)
                current_loss_streak = 0
            elif g.outcome == "loss":
                current_loss_streak += 1
                max_loss_streak = max(max_loss_streak, current_loss_streak)
                current_win_streak = 0
            else:
                current_win_streak = 0
                current_loss_streak = 0
                
        # Calculate daily play streak
        unique_dates = sorted(list(set(g.date_str for g in self.games)))
        max_daily_streak = 0
        current_daily_streak = 0
        prev_date = None
        
        for d_str in unique_dates:
            curr_date = datetime.strptime(d_str, "%Y-%m-%d").date()
            if prev_date is None:
                current_daily_streak = 1
            else:
                delta = (curr_date - prev_date).days
                if delta == 1:
                    current_daily_streak += 1
                elif delta > 1:
                    current_daily_streak = 1
            max_daily_streak = max(max_daily_streak, current_daily_streak)
            prev_date = curr_date
            
        return max_win_streak, max_loss_streak, max_daily_streak

    def calculate_openings(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Analyzes opening repertoires and outputs the Top 5 and Worst 5 openings
        played by the user (requiring at least 4 matches).
        """
        opening_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0, "draws": 0})
        
        for g in self.games:
            # We only track openings if name is valid
            name = g.opening
            if not name or name == "Unknown Opening" or name == "*":
                continue
            opening_stats[name]["games"] += 1
            if g.outcome == "win":
                opening_stats[name]["wins"] += 1
            elif g.outcome == "loss":
                opening_stats[name]["losses"] += 1
            else:
                opening_stats[name]["draws"] += 1
                
        # Calculate win rates
        processed = []
        for name, stats in opening_stats.items():
            if stats["games"] < 4:
                continue
            win_rate = round((stats["wins"] / stats["games"]) * 100, 1)
            processed.append({
                "opening": name,
                "games": stats["games"],
                "wins": stats["wins"],
                "losses": stats["losses"],
                "draws": stats["draws"],
                "win_rate": win_rate
            })
            
        top_openings = sorted(processed, key=lambda x: (x["win_rate"], x["games"]), reverse=True)[:5]
        worst_openings = sorted(processed, key=lambda x: (x["win_rate"], -x["games"]))[:5]
        
        return top_openings, worst_openings

    def find_impressive_matches(self) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        """
        Selects notable matches:
        1. Biggest Upset (user won against highest rating difference)
        2. Fastest Win (fewest moves, min 4 moves)
        3. Longest Marathon (highest move count)
        """
        biggest_upset = None
        biggest_gap = -9999
        
        fastest_win = None
        min_moves = 9999
        
        longest_game = None
        max_moves = 0
        
        for g in self.games:
            # 1. Upset
            if g.outcome == "win":
                gap = g.opponent_rating - g.player_rating
                if gap > biggest_gap:
                    biggest_gap = gap
                    biggest_upset = g
                    
            # 2. Fastest Win
            if g.outcome == "win" and g.moves_count >= 4:
                if g.moves_count < min_moves:
                    min_moves = g.moves_count
                    fastest_win = g
                    
            # 3. Longest Marathon
            if g.moves_count > max_moves:
                max_moves = g.moves_count
                longest_game = g
                
        # Format outputs as serializable dicts
        def format_game(game: StandardGame) -> Dict[str, Any]:
            if not game:
                return {}
            return {
                "opponent": game.opponent_name,
                "player_rating": game.player_rating,
                "opponent_rating": game.opponent_rating,
                "outcome": game.outcome,
                "moves": game.moves_count,
                "date": game.date_str,
                "url": game.url,
                "opening": game.opening
            }

        return format_game(biggest_upset), format_game(fastest_win), format_game(longest_game)

    def determine_archetype_and_rarity(self, win_rate: float, peak_elo: int, total_games: int) -> Tuple[str, str]:
        """
        Classifies the player into one of the custom Chess Personas and assigns a Rarity Tier.
        """
        # Default fallback
        archetype = "The Fortress"
        rarity_tier = "COMMON"
        
        # Count time control popularity
        variants = defaultdict(int)
        for g in self.games:
            variants[g.variant] += 1
            
        bullet_count = variants.get("bullet", 0)
        is_bullet_bandit = bullet_count / max(len(self.games), 1) > 0.7
        
        # Streaks and stats
        win_streak, _, _ = self.calculate_streaks()
        
        # Classification rules
        if is_bullet_bandit:
            archetype = "The Bullet Bandit"
            rarity_tier = "RARE"
        elif win_streak >= 12 or peak_elo > 2000:
            archetype = "The Sniper"
            rarity_tier = "EPIC"
        elif win_rate >= 56.0:
            archetype = "The Wizard"
            rarity_tier = "EPIC"
        elif total_games > 3000:
            # Outlier activity
            archetype = "The Machine"
            rarity_tier = "LEGENDARY"
        elif win_rate < 43.0:
            archetype = "The Coffeehouse Player"
            rarity_tier = "COMMON"
        else:
            # Fallback based on variance
            archetype = "The Brick Wall"
            rarity_tier = "COMMON"
            
        return archetype, rarity_tier

    def generate(self) -> Dict[str, Any]:
        """
        Orchestrates all calculation components to output the final results dictionary.
        """
        if not self.games:
            return {}
            
        wins = sum(1 for g in self.games if g.outcome == "win")
        losses = sum(1 for g in self.games if g.outcome == "loss")
        draws = sum(1 for g in self.games if g.outcome == "draw")
        total_games = len(self.games)
        win_rate = round((wins / total_games) * 100, 2) if total_games > 0 else 0.0
        
        peak_elo = max(g.player_rating for g in self.games)
        win_streak, loss_streak, daily_streak = self.calculate_streaks()
        total_hours = self.calculate_duration()
        top_openings, worst_openings = self.calculate_openings()
        
        upset, fastest, longest = self.find_impressive_matches()
        
        # Calculate elo history (Monthly average)
        monthly_elos = defaultdict(list)
        for g in self.games:
            # YYYY-MM
            month_key = g.date_str[:7]
            monthly_elos[month_key].append(g.player_rating)
            
        elo_history = []
        for m_str in sorted(monthly_elos.keys()):
            avg_rating = int(sum(monthly_elos[m_str]) / len(monthly_elos[m_str]))
            elo_history.append({"month": m_str, "rating": avg_rating})
            
        # Elo change
        start_rating = self.games[0].player_rating
        end_rating = self.games[-1].player_rating
        elo_change = {
            "start": start_rating,
            "end": end_rating,
            "diff": end_rating - start_rating
        }
        
        # Games by variant
        variant_counts = defaultdict(int)
        for g in self.games:
            variant_counts[g.variant] += 1
        games_by_variant = [{"variant": v, "count": c} for v, c in variant_counts.items()]
        
        # Archetype and Rarity
        archetype, rarity_tier = self.determine_archetype_and_rarity(win_rate, peak_elo, total_games)

        # Assemble impressive matches list (excluding empty results)
        matches_list = []
        if upset:
            matches_list.append({"type": "biggest_upset", **upset})
        if fastest:
            matches_list.append({"type": "fastest_win", **fastest})
            
        return {
            "total_games": total_games,
            "total_hours": total_hours,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "win_rate": win_rate,
            "peak_elo": peak_elo,
            "longest_win_streak": win_streak,
            "longest_loss_streak": loss_streak,
            "longest_daily_streak": daily_streak,
            "tournament_count": 0, # Placeholder
            "brilliant_moves_count": 0, # Phase 2
            "games_by_variant": games_by_variant,
            "elo_history": elo_history,
            "elo_change": elo_change,
            "longest_game": longest,
            "top_openings": top_openings,
            "worst_openings": worst_openings,
            "impressive_matches": matches_list,
            "archetype": archetype,
            "rarity_tier": rarity_tier
        }
