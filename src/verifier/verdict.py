from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional
from verifier.vc import VC

@dataclass(frozen=True)
class Verdict:
    status: Literal["proved", "failed", "unknown"]
    model: Optional[Dict[str, Any]] = None # при status == "failed"
    reason: Optional[str] = None # при status == "unknown"
    failed_vcs: Optional[List[VC]] = None # какие именно VC не удалось доказать / были опровергнуты
    unknown_vcs: Optional[List[VC]] = None # VC, которые решатель не смог классифицировать

    def is_proved(self) -> bool:
        return self.status == "proved"

    def is_failed(self) -> bool:
        return self.status == "failed"

    def is_unknown(self) -> bool:
        return self.status == "unknown"