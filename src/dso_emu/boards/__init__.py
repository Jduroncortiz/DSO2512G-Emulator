from .base import BoardProfile, MemoryRegion
from .v10_1_1_iii import V10_1_1_III_PROFILE
from .v9_14_stub import V9_14_PROFILE_STUB

BOARD_PROFILES: dict[str, BoardProfile] = {
    V10_1_1_III_PROFILE.name: V10_1_1_III_PROFILE,
    V9_14_PROFILE_STUB.name: V9_14_PROFILE_STUB,
}

__all__ = [
    "BoardProfile",
    "MemoryRegion",
    "BOARD_PROFILES",
    "V10_1_1_III_PROFILE",
    "V9_14_PROFILE_STUB",
]
