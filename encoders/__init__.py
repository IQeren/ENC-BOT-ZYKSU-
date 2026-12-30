from .enc1_hard_v2 import encode as enc1
from .enc2_hard_v1 import encode as enc2
from .enc3_omega_final import encode as enc3
from .enc4_digit_omega import encode as enc4
from .enc5_emoji import encode as enc5
from .enc6_shuffle import encode as enc6

TOOLS = {
    "enc1": ("🔐 ENC 1 — PASSWORD HARD V2", enc1, True),
    "enc2": ("🔐 ENC 2 — PASSWORD HARD V1", enc2, True),
    "enc3": ("⚡ ENC 3 — OMEGA FINAL", enc3, False),
    "enc4": ("🔢 ENC 4 — DIGITS OMEGA", enc4, False),
    "enc5": ("😀 EMOJI — EMOJI ENCODED", enc5, False),
    "enc6": ("🔀 ENC 6 — SHUFFLE VM", enc6, False),
}