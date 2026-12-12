from dataclasses import dataclass
from datetime import date

@dataclass(frozen=True)
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int

@dataclass(frozen=True)
class Quote:
    symbol: str
    price: float
    prev_close: float
    timestamp: str
    source: str
    delay_note: str = ""
