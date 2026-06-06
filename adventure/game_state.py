import time
from typing import Dict, Optional

from adventure.models import GameSession, AdventureStatus


class GameManager:
    """内存中的游戏会话管理器"""

    def __init__(self):
        self._sessions: Dict[int, GameSession] = {}

    def create_session(self, group_id: int) -> GameSession:
        session = GameSession(
            group_id=group_id,
            created_at=time.time(),
        )
        self._sessions[group_id] = session
        return session

    def get_session(self, group_id: int) -> Optional[GameSession]:
        return self._sessions.get(group_id)

    def remove_session(self, group_id: int):
        self._sessions.pop(group_id, None)

    def has_active_session(self, group_id: int) -> bool:
        session = self.get_session(group_id)
        if session is None:
            return False
        return session.status in (AdventureStatus.SIGNUP, AdventureStatus.ACTIVE)


game_manager = GameManager()
