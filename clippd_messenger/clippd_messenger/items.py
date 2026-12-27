from dataclasses import dataclass
from typing import Literal

@dataclass
class RankingItem:
    division: str
    name: str
    gender: Literal["men", "women"] = "men"
    ranking: int | None = None