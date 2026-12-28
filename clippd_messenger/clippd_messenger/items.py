from dataclasses import dataclass
from typing import Literal


def normalize_division(value: str) -> str:
    division = " ".join(str(value).upper().split())
    if division in {"NAIA", "NJCAA I", "NJCAA II", "NJCAA III"}:
        return division

    for number, roman in enumerate(("I", "II", "III"), start=1):
        for prefix in ("", "D", "DIVISION ", "NCAA DIVISION "):
            if division in (f"{prefix}{number}", f"{prefix}{roman}"):
                return f"NCAA Division {roman}"
    raise ValueError("Use an NCAA division (1, 2, 3), NAIA, or NJCAA I, II or III")


@dataclass
class RankingItem:
    division: str
    name: str
    gender: Literal["men", "women"] = "men"
    ranking: int | None = None

    def __post_init__(self):
        self.division = normalize_division(self.division)
        self.name = " ".join(self.name.split())
        if not self.name:
            raise ValueError("A team name is required")
        gender = self.gender.strip().lower().replace("’", "'").removesuffix("'s")
        if gender not in ("men", "women"):
            raise ValueError("Gender must be 'men' or 'women'")
        self.gender = gender
