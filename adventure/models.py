from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional


class AdventureStatus(Enum):
    SIGNUP = "signup"
    ACTIVE = "active"
    FINISHED = "finished"
    CANCELLED = "cancelled"


@dataclass
class Player:
    user_id: int
    nickname: str
    role_name: str = ""
    joined_order: int = 0


@dataclass
class RoundInfo:
    round_number: int
    leader_id: int
    story_text: str
    choices: List[str]
    chosen_option: int = 0


@dataclass
class GameSession:
    group_id: int
    status: AdventureStatus = AdventureStatus.SIGNUP
    theme: str = ""
    players: List[Player] = field(default_factory=list)
    current_round: int = 0
    leader_index: int = 0
    message_history: List[dict] = field(default_factory=list)
    rounds: List[RoundInfo] = field(default_factory=list)
    created_at: float = 0.0

    @property
    def current_leader(self) -> Optional[Player]:
        if not self.players:
            return None
        return self.players[self.leader_index % len(self.players)]

    def advance_to_next_leader(self):
        self.leader_index = (self.leader_index + 1) % len(self.players)
        self.current_round += 1

    def remove_player(self, user_id: int) -> bool:
        """移除玩家并修正 leader_index，返回 True 表示有玩家被移除"""
        old_len = len(self.players)
        self.players = [p for p in self.players if p.user_id != user_id]
        if len(self.players) == old_len:
            return False

        # 如果队长在 ACTIVE 状态下退队，调整 leader_index
        if self.status == AdventureStatus.ACTIVE and self.leader_index >= len(self.players):
            self.leader_index = max(0, len(self.players) - 1)

        return True
