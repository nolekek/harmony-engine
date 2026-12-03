"""
Central Brigade Rule Engine for four-part voice leading and texture validation.
Executes hard-gate rule checks and computes soft heuristic costs for dynamic programming.
"""

from typing import Any, Mapping
import json
import logging
from pathlib import Path

from src.harmony.core.types import (
    RuleViolation,
    ValidationResult,
    to_satb,
    parse_key,
    parse_chord_symbol,
)
from src.harmony.rules.spacing import validate_spacing
from src.harmony.rules.voice_leading import validate_voice_leading
from src.harmony.rules.doubling import (
    check_doubling,
    get_triad_tones,
    required_bass_pc_for,
    chord_tone_pcs,
)
from src.harmony.rules.resolutions import validate_resolutions
from src.harmony.rules.chromatic import validate_chromatic_rules
from src.harmony.rules.non_chord_tones import classify_nct

logger = logging.getLogger(__name__)

DOMINANT_GROUP = {"D", "D7", "D6", "D65", "D43", "D2"}
SUBDOMINANT_GROUP = {"S", "S6", "S64", "s", "s6", "s64", "II", "II6", "II65"}
_MEDIANT_FUNCTIONS = frozenset({"III", "III6"})
_CONSECUTIVE_MEDIANTS = "SYNTAX_NO_CONSECUTIVE_III6"


def _continuing_mediant(
    previous: str,
    current: str,
    *,
    rearticulation: bool,
    is_downbeat: bool,
    phrase_boundary: bool,
    metric_strength: float | None,
) -> bool:
    # MetricGrid ranks off-beats and weak beats 0 and 1. A caller supplying
    # no metric evidence must not silently turn a new chord into a hold.
    return (
        rearticulation and previous == current and current.upper() in _MEDIANT_FUNCTIONS
        and not is_downbeat and not phrase_boundary
        and metric_strength in (0, 1)
    )


def check_syntax_rules(
    prev_chord: Any | None,
    curr_chord: Any | None,
    is_downbeat: bool = False,
    phrase_boundary: bool = False,
    metric_strength: float | None = None,
    next_metric_strength: float | None = None,
    next_chord: Any = None,
    *,
    rearticulation: bool = False,
) -> list[RuleViolation]:
    """
    Core Brigade syntax rules for harmonic functional progressions:
    - K64 cannot appear as initial chord of piece
    - K64 must be placed on a strong/downbeat
    - D -> S prohibition: strictly forbidden inside phrases, permitted only at phrase boundaries
    - Dominant cannot regress to K64
    - K64 must resolve to Dominant (D or D7)
    """
    violations: list[RuleViolation] = []
    curr_sym = parse_chord_symbol(curr_chord) if curr_chord is not None else ""
    prev_sym = parse_chord_symbol(prev_chord) if prev_chord is not None else ""

    # K64 is strictly forbidden as initial chord of a progression
    if curr_sym == "K64" and (prev_chord is None or prev_sym == ""):
        violations.append(
            RuleViolation(
                rule_id="CADENCE_K64_INITIAL",
                severity="hard_gate",
                penalty=100000.0,
                description=(
                    "K64 is forbidden as the initial chord of a piece; "
                    "it must appear only in a cadential progression"
                ),
            )
        )

    # Printed p.56: K64 is metrically stronger than its following D/D7.
    # Without relative context retain the legacy strong-beat requirement.
    relative_context = metric_strength is not None and next_metric_strength is not None and next_chord is not None
    metric_ok = (metric_strength > next_metric_strength and parse_chord_symbol(next_chord) in ("D", "D7")) if relative_context else is_downbeat
    if curr_sym == "K64" and not metric_ok:
        violations.append(
            RuleViolation(
                rule_id="CADENCE_K64_STRONG_BEAT",
                severity="hard_gate",
                penalty=100000.0,
                description=(
                    "K64 must appear on a downbeat (strong or relatively strong beat) "
                    "before resolving to D or D7"
                ),
            )
        )

    # Functional regression prohibition: D -> S (forbidden inside phrase, allowed on phrase boundary)
    if (prev_sym in DOMINANT_GROUP or prev_sym.startswith("DD")) and curr_sym in SUBDOMINANT_GROUP:
        if not phrase_boundary:
            violations.append(
                RuleViolation(
                    rule_id="SYNTAX_NO_D_TO_S",
                    severity="hard_gate",
                    penalty=100000.0,
                    description=(
                        f"Forbidden functional regression from dominant group ({prev_sym}) "
                        f"to subdominant group ({curr_sym})"
                    ),
                )
            )

    # Dominant cannot move to K64 (D -> K64 regression)
    if prev_sym in DOMINANT_GROUP and curr_sym == "K64":
        violations.append(
            RuleViolation(
                rule_id="SYNTAX_NO_D_TO_K64",
                severity="hard_gate",
                penalty=100000.0,
                description=f"Forbidden regression from dominant ({prev_sym}) to K64",
            )
        )

    # K64 must resolve to dominant (D or D7)
    if prev_sym == "K64" and curr_sym not in ("D", "D7"):
        violations.append(
            RuleViolation(
                rule_id="SYNTAX_K64_MUST_RESOLVE_TO_D",
                severity="hard_gate",
                penalty=100000.0,
                description=f"K64 must resolve to D or D7, got {curr_sym}",
            )
        )

    # A weak re-attack of the exact same harmony is not a second harmony.
    # The planner may provisionally match the soprano; realization/grading
    # must prove every voice stayed put. Accented repeats and actual changes
    # of voicing or inversion are still forbidden.
    sustained_mediant = _continuing_mediant(
        prev_sym, curr_sym, rearticulation=rearticulation, is_downbeat=is_downbeat,
        phrase_boundary=phrase_boundary, metric_strength=metric_strength,
    )
    if prev_sym.upper() in _MEDIANT_FUNCTIONS and curr_sym.upper() in _MEDIANT_FUNCTIONS and not sustained_mediant:
        violations.append(
            RuleViolation(
                rule_id=_CONSECUTIVE_MEDIANTS,
                severity="hard_gate",
                penalty=100000.0,
                description=f"Consecutive mediant chords ({prev_sym} -> {curr_sym}) are strictly forbidden",
            )
        )

    return violations


def check_bass_inversion(
    curr_voicing: Any,
    curr_chord: Any | None,
    key: Any = None,
) -> list[RuleViolation]:
    """
    Hard gate: the bass must sound the pitch class required by the declared
    function + figured-bass inversion (5/3, 7: root; 6, 6/5: third; 6/4, 4/3:
    fifth; 2: seventh; K64: fifth). Uses required_bass_pc_for — the same single
    source of truth the solver state generator prunes candidates with.
    """
    if curr_chord is None:
        return []
    sym = parse_chord_symbol(curr_chord)
    if not sym:
        return []
    tonic_pc, mode = parse_key(key) if key is not None else (0, "MAJOR")
    required = required_bass_pc_for(curr_chord, tonic_pc, mode)
    if required is None:
        return []
    bass_pc = to_satb(curr_voicing)[3] % 12
    if bass_pc == required % 12:
        return []
    return [
        RuleViolation(
            rule_id="BASS_INVERSION_MISMATCH",
            severity="hard_gate",
            penalty=100000.0,
            description=(
                f"Bass pitch class {bass_pc} contradicts the figured bass of '{sym}': "
                f"the declared function and inversion require bass pitch class {required % 12}"
            ),
            voices=(3,),
        )
    ]


def check_foreign_tones(
    curr_voicing: Any,
    curr_chord: Any | None,
    key: Any = None,
    prev_voicing: Any | None = None,
    next_voicing: Any | None = None,
    is_downbeat: bool = False,
    next_chord: Any = None,
    next_soprano_pitch: int | None = None,
) -> list[RuleViolation]:
    """
    Hard gate: every sounding pitch must belong to the declared chord unless the
    existing NCT classifier (classify_nct) recognizes it as a legal melodic
    embellishment (passing / neighbor / suspension) in the melodic context of
    its own voice. Voice-agnostic: applies to all four voices. classify_nct
    requires both the previous and the next pitch of the voice; without full
    context the tone cannot be classified and is therefore not flagged.
    """
    if curr_chord is None or prev_voicing is None or (next_voicing is None and next_soprano_pitch is None):
        return []
    tonic_pc, mode = parse_key(key) if key is not None else (0, "MAJOR")
    allowed = chord_tone_pcs(curr_chord, tonic_pc, mode)
    if not allowed:
        return []
    curr_satb = to_satb(curr_voicing)
    prev_satb = to_satb(prev_voicing)
    next_satb = to_satb(next_voicing) if next_voicing is not None else None
    next_pcs = chord_tone_pcs(next_chord, tonic_pc, mode) if next_chord is not None else None
    sym = parse_chord_symbol(curr_chord)
    violations: list[RuleViolation] = []
    for idx in range(4):
        pitch = curr_satb[idx]
        if pitch % 12 in allowed:
            continue
        next_pitch = next_satb[idx] if next_satb is not None else next_soprano_pitch if idx == 0 else None
        if next_pitch is None:
            continue  # Do not invent the unknown future lower voices.
        nct = classify_nct(
            prev_pitch=prev_satb[idx],
            curr_pitch=pitch,
            next_pitch=next_pitch,
            chord_pcs=allowed,
            is_downbeat=is_downbeat,
            next_chord_pcs=next_pcs,
        )
        if nct in ("passing", "neighbor", "suspension", "anticipation"):
            continue
        violations.append(
            RuleViolation(
                rule_id="FOREIGN_TONE",
                severity="hard_gate",
                penalty=100000.0,
                description=(
                    f"Voice {idx} sounds pitch {pitch} (PC {pitch % 12}) foreign to chord "
                    f"'{sym}' and it is not a legal non-chord tone in its melodic context"
                ),
                voices=(idx,),
            )
        )
    return violations


class RuleEngine:
    """
    Central validation engine implementing Brigade Textbook (Способин et al.) rules.
    """

    def __init__(
        self,
        rules_catalog_path: str | Path | None = None,
        allow_extended_ranges: bool = False,
        weights: Mapping[str, float] | None = None,
        style_scorer: Any | None = None,
    ):
        self.allow_extended_ranges = allow_extended_ranges
        self.rules_registry: dict[str, dict[str, Any]] = {}
        self.weights: dict[str, float] = {
            "shortest_path": 1.0,
            "direct_bass_penalty": 3.0,
            "bass_leap_penalty": 2.0,
        }
        if weights:
            self.weights.update(weights)
        self.style_scorer = style_scorer

        self._load_catalog(rules_catalog_path)

    def get_rule_description(self, rule_id: str) -> str | None:
        """Returns the human-readable description of a rule from the catalog if loaded."""
        rule = self.rules_registry.get(rule_id)
        if rule and isinstance(rule, dict) and "description" in rule:
            return rule["description"]
        return None

    def _load_catalog(self, path: str | Path | None) -> None:
        catalog_path = None
        if path:
            p = Path(path)
            if p.exists():
                catalog_path = p
        else:
            default_p = Path(__file__).resolve().parents[3] / "docs" / "brigade_rules.json"
            if default_p.exists():
                catalog_path = default_p

        if catalog_path and catalog_path.exists():
            try:
                data = json.loads(catalog_path.read_text(encoding="utf-8"))
                for r in data.get("rules", []):
                    rid = r.get("id")
                    if rid:
                        self.rules_registry[rid] = r
            except Exception as exc:
                logger.warning("rule catalog load failed: %s", exc)

    def check_syntax(
        self,
        prev_chord: Any | None,
        curr_chord: Any | None,
        is_downbeat: bool = False,
        phrase_boundary: bool = False,
        metric_strength: float | None = None,
        next_metric_strength: float | None = None,
        next_chord: Any = None,
    ) -> list[RuleViolation]:
        """
        Validates macro harmonic syntax using the unified check_syntax_rules predicate.
        """
        return check_syntax_rules(
            prev_chord=prev_chord,
            curr_chord=curr_chord,
            is_downbeat=is_downbeat,
            phrase_boundary=phrase_boundary,
            metric_strength=metric_strength, next_metric_strength=next_metric_strength, next_chord=next_chord,
        )

    _OPENING_PENALTY: dict[str, float] = {
        "T": 0.0, "t": 0.0,
        "T6": 1.0, "t6": 1.0,
        "VI": 2.0, "vi": 2.0,
        "S": 3.0, "S6": 3.0, "s": 3.0, "s6": 3.0,
        "II": 3.0, "II6": 3.0,
        "III": 4.0, "III6": 4.0,
        "D": 5.0, "D6": 5.0, "D7": 5.0,
    }

    def compute_initial_cost(
        self,
        voicing: Any,
        chord: Any = None,
        key: Any = None,
    ) -> float:
        """
        Computes heuristic cost for the starting state (step 0).
        Penalizes extreme vocal registers, wide spacing gaps, and adjacent unisons,
        and prefers a tonic opening (T > T6 > VI...). Guarantees step 0 cost >= 0.0.
        """
        satb = to_satb(voicing)
        cost = 1.0

        # Functional opening preference: classical exercises open on the tonic,
        # not on a mediant/submediant wandering chord.
        if chord is not None:
            sym = parse_chord_symbol(chord)
            if key is not None:
                tonic_pc, mode = parse_key(key)
                is_minor = "MINOR" in str(mode).upper()
                tonic_tones = {tonic_pc, (tonic_pc + 3 if is_minor else tonic_pc + 4) % 12, (tonic_pc + 7) % 12}
                if satb[0] % 12 in tonic_tones:
                    if sym in ("T", "t"):
                        cost += 0.0
                    elif sym in ("T6", "t6"):
                        cost += 1.0
                    else:
                        cost += 20.0
                else:
                    cost += self._OPENING_PENALTY.get(sym, 6.0)
            else:
                cost += self._OPENING_PENALTY.get(sym, 6.0)

        # Distance from center of comfortable vocal tessitura:
        # S ~ 69 (A4), A ~ 62 (D4), T ~ 55 (G3), B ~ 47 (B2)
        cost += abs(satb[0] - 69) * 0.05
        cost += abs(satb[1] - 62) * 0.05
        cost += abs(satb[2] - 55) * 0.05
        cost += abs(satb[3] - 47) * 0.05

        # Penalize adjacent voice unisons (S==A, A==T, T==B)
        if satb[0] == satb[1]:
            cost += 4.0
        if satb[1] == satb[2]:
            cost += 3.0
        if satb[2] == satb[3]:
            cost += 4.0

        # Penalize upper voice spacing gaps > 8 semitones
        gap_sa = satb[0] - satb[1]
        gap_at = satb[1] - satb[2]
        gap_tb = satb[2] - satb[3]
        if gap_sa > 8:
            cost += (gap_sa - 8) * 0.25
        if gap_at > 8:
            cost += (gap_at - 8) * 0.25
        if gap_tb > 16:
            cost += (gap_tb - 16) * 0.15

        return round(cost, 2)

    def compute_soft_cost(
        self,
        prev_voicing: Any,
        curr_voicing: Any,
    ) -> float:
        """
        Computes non-negative heuristic transition cost (REPORT #53):
        - Movement cost of middle voices (Alto + Tenor)
        - Direct motion penalty between Soprano and Bass
        - Smooth bass line preference
        Guarantees cost >= 0.0.
        """
        prev_satb = to_satb(prev_voicing)
        curr_satb = to_satb(curr_voicing)

        cost = 0.0

        # Law of shortest path: |dA| + |dT|
        da = abs(curr_satb[1] - prev_satb[1])
        dt = abs(curr_satb[2] - prev_satb[2])
        movement_cost = (da + dt) * self.weights.get("shortest_path", 1.0)
        cost += movement_cost

        # Bass vs Soprano relative motion: non-negative scheme
        # (contrary motion ds*db < 0 simply earns no penalty — former no-op branch removed)
        ds = curr_satb[0] - prev_satb[0]
        db = curr_satb[3] - prev_satb[3]
        if ds != 0 and db != 0:
            if ds * db > 0:
                cost += self.weights.get("direct_bass_penalty", 3.0)

        # Smooth bass line: penalty for leaps wider than a fifth (> 7 semitones)
        abs_db = abs(db)
        if abs_db > 7:
            cost += self.weights.get("bass_leap_penalty", 2.0) * ((abs_db - 7) / 2.0)

        # Neuro-symbolic style prior scorer (if provided)
        if self.style_scorer is not None:
            cost += self.style_scorer.score_transition(prev_satb, curr_satb)

        return max(0.0, cost)

    _DOMINANT_FAMILY = {
        "D", "d", "D6", "d6", "D7", "d7", "D65", "d65", "D43", "d43", "D2", "d2",
        "K64", "k64",
    }

    def compute_functional_cost(
        self,
        prev_chord: Any | None,
        curr_chord: Any | None,
        is_final_chord: bool = False,
        key: Any = None,
    ) -> float:
        """Non-negative harmonic-quality cost.

        Cadences must be prepared by a dominant (authentic cadence); wandering
        mediant/submediant chords outside a deceptive resolution are penalized.
        """
        if prev_chord is None or curr_chord is None:
            return 0.0
        prev_sym = parse_chord_symbol(prev_chord)
        curr_sym = parse_chord_symbol(curr_chord)
        cost = 0.0

        if is_final_chord:
            if curr_sym in ("T", "t"):
                if prev_sym in ("D7", "d7", "D65", "d65", "D", "d"):
                    cost += 0.0
                elif prev_sym in ("D6", "d6", "D43", "d43", "D2", "d2"):
                    cost += 0.8  # weaker inversions of the dominant
                elif prev_sym in ("VI", "vi"):
                    cost += 8.0  # deceptive cadence as the final is weak
                elif prev_sym in ("K64", "k64"):
                    cost += 10.0  # K64 directly to T without D resolution
                elif prev_sym in ("T6", "t6"):
                    cost += 50.0  # T6 in final approach is unacceptable
                elif prev_sym in SUBDOMINANT_GROUP or prev_sym in ("S", "s", "S6", "s6", "II", "ii", "II6", "ii6", "II7", "ii7", "II65", "ii65"):
                    cost += 4.0  # plagal cadence (allowed when dominant impossible)
                elif prev_sym in ("T", "t"):
                    cost += 4.0  # stasis on final tonic
                else:
                    cost += 10.0  # unprepared final tonic
            elif curr_sym in ("T6", "t6"):
                cost += 50.0  # T6 in final is unacceptable
            elif curr_sym in ("D", "d"):
                cost += 0.5  # half cadence is legitimate but less conclusive
            elif curr_sym in ("VI", "vi"):
                cost += 1.0  # deceptive cadence
            else:
                cost += 10.0
            return cost

        if curr_sym in ("III", "iii", "III6", "iii6"):
            is_minor = False
            if key is not None:
                try:
                    _, mode = parse_key(key)
                    is_minor = "MINOR" in str(mode).upper()
                except Exception:
                    pass
            if not is_minor:
                cost += 20.0
            else:
                cost += 3.0
        # Chains of III6/VI as patches
        if (prev_sym in ("III", "iii", "III6", "iii6") and curr_sym in ("VI", "vi")) or \
           (prev_sym in ("VI", "vi") and curr_sym in ("III", "iii", "III6", "iii6")):
            cost += 8.0
        if curr_sym in ("VI", "vi") and prev_sym not in self._DOMINANT_FAMILY:
            cost += 2.0
        if prev_sym in self._DOMINANT_FAMILY and curr_sym in ("VI", "vi"):
            cost += 0.5
        return cost

    def validate(
        self,
        prev_voicing: Any | None,
        curr_voicing: Any,
        prev_chord: Any | None = None,
        curr_chord: Any | None = None,
        key: Any = None,
        is_downbeat: bool = False,
        is_final_chord: bool = False,
        phrase_boundary: bool = False,
        prev2_voicing: Any | None = None,
        next_voicing: Any | None = None,
        prev2_chord: Any | None = None,
        next_chord: Any | None = None,
        next_soprano_pitch: int | None = None,
        metric_strength: float | None = None,
        next_metric_strength: float | None = None,
    ) -> ValidationResult:
        """
        Validates transition from prev_voicing to curr_voicing or evaluates
        a single starting vertical slice if prev_voicing is None.
        next_voicing (optional) supplies the forward melodic context required
        by the FOREIGN_TONE gate to classify non-chord tones per voice.
        """
        violations: list[RuleViolation] = []

        # 1. Static checks on current vertical slice
        violations.extend(
            validate_spacing(curr_voicing, allow_extended=self.allow_extended_ranges)
        )
        violations.extend(
            check_doubling(
                curr_voicing,
                curr_chord,
                key=key,
                prev_chord=prev_chord,
                is_final_chord=is_final_chord,
                prev_voicing=prev_voicing,
            )
        )
        violations.extend(
            check_bass_inversion(curr_voicing, curr_chord, key=key)
        )
        violations.extend(
            check_foreign_tones(
                curr_voicing,
                curr_chord,
                key=key,
                prev_voicing=prev_voicing,
                next_voicing=next_voicing,
                is_downbeat=is_downbeat,
                next_chord=next_chord, next_soprano_pitch=next_soprano_pitch,
            )
        )

        # 2. Macro syntax checks (metric placement & regression)
        syntax_violations = self.check_syntax(
            prev_chord,
            curr_chord,
            is_downbeat=is_downbeat,
            phrase_boundary=phrase_boundary,
            metric_strength=metric_strength,
            next_metric_strength=next_metric_strength,
            next_chord=next_chord,
        )
        if (
            prev_voicing is not None
            and any(v.rule_id == _CONSECUTIVE_MEDIANTS for v in syntax_violations)
            and _continuing_mediant(
                parse_chord_symbol(prev_chord), parse_chord_symbol(curr_chord),
                rearticulation=to_satb(prev_voicing) == to_satb(curr_voicing),
                is_downbeat=is_downbeat, phrase_boundary=phrase_boundary,
                metric_strength=metric_strength,
            )
        ):
            syntax_violations = [v for v in syntax_violations if v.rule_id != _CONSECUTIVE_MEDIANTS]
        violations.extend(syntax_violations)

        # 3. Transition checks (if previous voicing is present)
        soft_cost = 0.0
        if prev_voicing is not None:
            violations.extend(
                validate_voice_leading(
                    prev_voicing,
                    curr_voicing,
                    key=key,
                    prev_chord=prev_chord,
                    curr_chord=curr_chord,
                    prev2_voicing=prev2_voicing,
                    prev2_chord=prev2_chord,
                )
            )
            violations.extend(
                validate_resolutions(
                    prev_voicing,
                    curr_voicing,
                    prev_chord,
                    curr_chord,
                    key=key,
                    prev2_voicing=prev2_voicing, prev2_chord=prev2_chord,
                )
            )
            violations.extend(
                validate_chromatic_rules(
                    prev_voicing,
                    curr_voicing,
                    key=key,
                    prev_chord=prev_chord,
                    curr_chord=curr_chord,
                )
            )
            soft_cost = self.compute_soft_cost(prev_voicing, curr_voicing)
            soft_cost += self.compute_functional_cost(
                prev_chord, curr_chord, is_final_chord=is_final_chord, key=key
            )
            # Penalize repeating identical chord on moving soprano note
            if prev_chord is not None and curr_chord is not None:
                prev_sym = parse_chord_symbol(prev_chord)
                curr_sym = parse_chord_symbol(curr_chord)
                prev_s = to_satb(prev_voicing)[0]
                curr_s = to_satb(curr_voicing)[0]
                if prev_sym == curr_sym and prev_s != curr_s:
                    soft_cost += 5.0
                    # Requirement 3: Final T,T with different soprano notes soft penalty (+6)
                    if is_final_chord and curr_sym in ("T", "t"):
                        soft_cost += 6.0
        else:
            soft_cost = self.compute_initial_cost(curr_voicing, chord=curr_chord, key=key)

        # Cadential final chord validation:
        if is_final_chord:
            curr_sym = parse_chord_symbol(curr_chord)
            prev_sym = parse_chord_symbol(prev_chord) if prev_chord is not None else ""
            if curr_sym in ("K64", "k64"):
                violations.append(
                    RuleViolation(
                        rule_id="CADENCE_K64_FINAL",
                        severity="hard_gate",
                        penalty=100000.0,
                        description="K64 must resolve to D/D7 and cannot be the final chord",
                    )
                )
            elif curr_sym[-1:] in ("7", "2") or curr_sym[-2:] in ("65", "43"):
                violations.append(
                    RuleViolation(
                        rule_id="CADENCE_FINAL_SEVENTH_FORBIDDEN",
                        severity="hard_gate",
                        penalty=100000.0,
                        description=(
                            f"Final chord cannot be a seventh chord ({curr_sym}); "
                            "a cadence closes on a triad (T, D or VI)"
                        ),
                    )
                )
            elif curr_sym in ("T6", "t6", "D6", "d6", "D65", "d65", "D43", "d43", "D2", "d2", "VII6", "vii6", "VII", "vii", "S6", "s6", "II6", "ii6", "III6", "iii6"):
                violations.append(
                    RuleViolation(
                        rule_id="CADENCE_FINAL_INVERSION_FORBIDDEN",
                        severity="hard_gate",
                        penalty=100000.0,
                        description=f"Final chord cannot be an inversion or non-cadential chord ({curr_sym}); must be root position T, D, or VI.",
                    )
                )
            elif curr_sym in ("VI", "vi"):
                # Requirement 2: Final VI permitted only after dominant (deceptive cadence) or mediant III/iii
                # Final VI after T/T6, subdominant (S, II, bVI) is hard-gate.
                # Only enforced when a predecessor chord exists (not applicable to n=1 melodies).
                if prev_chord is not None and prev_sym:
                    forbidden_preds = (
                        "bVI", "bVI6", "BVI", "BVI6", "bvi", "bvi6",
                        "S", "s", "S6", "s6", "II", "ii", "II6", "ii6", "II7", "ii7", "II65", "ii65",
                        "T", "t", "T6", "t6", "T53", "t53",
                    )
                    allowed_deceptive_preds = (
                        "D", "d", "D7", "d7", "D6", "d6", "D65", "d65", "D43", "d43", "D2", "d2",
                        "VII7", "vii7", "III", "iii"
                    )
                    if (
                        prev_sym in forbidden_preds
                        or prev_sym.upper().startswith("BVI")
                        or prev_sym in SUBDOMINANT_GROUP
                        or prev_sym.upper().startswith("T")
                        or prev_sym not in allowed_deceptive_preds
                    ):
                        violations.append(
                            RuleViolation(
                                rule_id="CADENCE_FINAL_VI_REQUIRES_DOMINANT",
                                severity="hard_gate",
                                penalty=100000.0,
                                description=(
                                    f"Final chord {curr_sym} (deceptive cadence) cannot follow "
                                    f"tonic or subdominant ({prev_sym}); must be preceded by a dominant."
                                ),
                            )
                        )
                    elif prev_sym in ("III", "iii"):
                        soft_cost += 15.0
            elif curr_sym in ("T", "t"):
                # Requirement 1: Final root T cannot be preceded by T6
                if prev_sym in ("T6", "t6"):
                    violations.append(
                        RuleViolation(
                            rule_id="CADENCE_FINAL_T6_FORBIDDEN",
                            severity="hard_gate",
                            penalty=100000.0,
                            description="T6 cannot precede final root position tonic T; must be dominant or plagal subdominant.",
                        )
                    )
            elif curr_sym in ("S", "s", "II", "ii"):
                tonic_pc, mode = parse_key(key)
                soprano_pc = to_satb(curr_voicing)[0] % 12
                t_tones = set(get_triad_tones("T", tonic_pc, mode))
                d_tones = set(get_triad_tones("D", tonic_pc, mode))
                vi_tones = set(get_triad_tones("VI", tonic_pc, mode))
                if soprano_pc in (t_tones | d_tones | vi_tones):
                    violations.append(
                        RuleViolation(
                            rule_id="CADENCE_FINAL_NON_CADENTIAL_FORBIDDEN",
                            severity="hard_gate",
                            penalty=100000.0,
                            description=(
                                f"Final chord cannot be subdominant root {curr_sym} when soprano "
                                f"pitch class {soprano_pc} belongs to T, D, or VI; authentic/half cadence required."
                            ),
                        )
                    )
                else:
                    soft_cost += 50.0 if curr_sym in ("S", "s") else 70.0

            # Outer voice direct motion (HIDDEN_FIFTHS_OCTAVES) is permitted in cadences as soft penalty
            adjusted: list[RuleViolation] = []
            for v in violations:
                if v.rule_id == "HIDDEN_FIFTHS_OCTAVES" and v.is_hard:
                    adjusted.append(
                        RuleViolation(
                            rule_id=v.rule_id,
                            severity="soft_penalty",
                            penalty=2.0,
                            description=v.description + " (permitted in final cadence)",
                            voices=v.voices,
                        )
                    )
                else:
                    adjusted.append(v)
            violations = adjusted

        # 4. Determine validity and final cost
        has_hard = any(v.is_hard for v in violations)
        if has_hard:
            return ValidationResult(
                is_valid=False,
                violations=violations,
                cost=float("inf"),
            )

        return ValidationResult(
            is_valid=True,
            violations=violations,
            cost=max(0.0, soft_cost),
        )

    def validate_voicing(
        self,
        voicing: Any,
        chord: Any | None = None,
        key: Any = None,
        is_downbeat: bool = False,
        is_final_chord: bool = False,
        prev2_voicing: Any | None = None,
    ) -> ValidationResult:
        """
        Convenience method to validate a single isolated vertical slice.
        """
        return self.validate(
            prev_voicing=None,
            curr_voicing=voicing,
            prev_chord=None,
            curr_chord=chord,
            key=key,
            is_downbeat=is_downbeat,
            is_final_chord=is_final_chord,
            prev2_voicing=prev2_voicing,
        )
