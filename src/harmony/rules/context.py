"""Narrow textbook exceptions requiring actual surrounding musical context."""

from typing import Any

from src.harmony.core.types import parse_chord_symbol, parse_key, to_satb


def passing_d43_upward_voices(
    prev2_voicing: Any, prev_voicing: Any, curr_voicing: Any,
    prev2_chord: Any, prev_chord: Any, curr_chord: Any, key: Any,
) -> frozenset[int]:
    """Printed p.93: ascending root-position T–D43–T6, seventh IV→V.

    Missing context is not permission. Verify bass factors and the complete
    dominant, not merely three chord labels supplied by a caller.
    """
    if prev2_voicing is None or prev2_chord is None:
        return frozenset()
    symbols = tuple(parse_chord_symbol(c).strip().upper().replace("/", "")
                    for c in (prev2_chord, prev_chord, curr_chord))
    if symbols[0] not in {"T", "T53"} or symbols[1:] != ("D43", "T6"):
        return frozenset()
    tonic, mode = parse_key(key) if key is not None else (0, "MAJOR")
    third = (tonic + (3 if "MINOR" in mode.upper() else 4)) % 12
    p2, prev, curr = map(to_satb, (prev2_voicing, prev_voicing, curr_voicing))
    if (p2[3] % 12, prev[3] % 12, curr[3] % 12) != (tonic, (tonic + 2) % 12, third):
        return frozenset()
    if prev[3] - p2[3] not in (1, 2) or curr[3] - prev[3] not in (1, 2):
        return frozenset()
    tonic_pcs = {tonic, third, (tonic + 7) % 12}
    if any(p % 12 not in tonic_pcs for p in p2 + curr):
        return frozenset()
    if {p % 12 for p in prev} != {(tonic + d) % 12 for d in (2, 5, 7, 11)}:
        return frozenset()
    return frozenset(i for i in range(3)
                     if prev[i] % 12 == (tonic + 5) % 12
                     and curr[i] % 12 == (tonic + 7) % 12
                     and curr[i] - prev[i] in (1, 2))


def passing_d43_fifth_pair(
    pair: tuple[int, int], prev2_voicing: Any, prev_voicing: Any, curr_voicing: Any,
    prev2_chord: Any, prev_chord: Any, curr_chord: Any, key: Any,
) -> bool:
    """Only the IV/VII→V/I upper-voice pair is covered by the p.93 exception."""
    upward = passing_d43_upward_voices(prev2_voicing, prev_voicing, curr_voicing,
                                      prev2_chord, prev_chord, curr_chord, key)
    if not upward:
        return False
    prev, curr = to_satb(prev_voicing), to_satb(curr_voicing)
    tonic, _ = parse_key(key) if key is not None else (0, "MAJOR")
    return any(i in upward and j < 3 and prev[j] % 12 == (tonic + 11) % 12
               and curr[j] % 12 == tonic and curr[j] - prev[j] == 1
               for i, j in (pair, pair[::-1]))
