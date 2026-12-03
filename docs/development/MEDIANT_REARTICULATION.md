# Rearticulation inside an unchanged mediant harmony

- Scope: YELLOW, internal event classification and score spelling. No REST schema,
  musical cost, or threshold changes; no new dependencies. Base: `52bc148` (UI),
  on top of `0963d2c` (published baseline).
- Reproduced on the owner's confirmed D-minor 2/4 melody (33 attacks, 16 bars).
  At bar 11, C5–C5 makes III and III6 the only chord-tone options. Previously
  all functional paths died before realization because the two attacks were
  treated as two separate harmonies.
- The planner provisionally permits a repeated pitch on a known weak beat
  with the same III/III6 symbol and no phrase boundary. The solver and grader
  require identical actual SATB pitches, not just the same symbol or soprano.
  A move between inversions, a changed pitch, an accented event, or unknown
  meter still does not bypass the gate. Neither soprano attack is removed or tied.
- MusicXML and text use context for spelling chordal leading tones: raised IV
  in DD and raised VII in the minor-key D/VII families. No MIDI pitch changes.

## Evidence

- Strict browser run, exact round trip through file import, harmonization, and
  downloadable MusicXML: all 33 soprano attacks match the source in bar, spelling,
  octave and duration; both dotted quarters retained. Under bar 11's two C5
  quarters, both verticals are C5–F4–A3–F3 (III).
- Separate grading: 0 hard violations, two diminished-fourth soft notices (tenor,
  bars 2 and 6). In both cases F4–C♯4 is followed by reiterated C♯4 and D4.
  In bar 9 DD (E–G♯–B) resolves to D (A–C♯–E), with soprano G♯4–A4.
- Existing full scores Holopov №54 and №58 still harmonize strictly and regrade
  with no hard violations. Linux: 987 tests passed; Windows desktop lifecycle
  excluded. Ruff checked the changed Python modules and the regression tests.
- Independent read-only review compared the full original/exported soprano,
  checked the gate's boundary cases and verified the tenor resolutions.
  Direct export with noncanonical aliases outside the normal solution route
  continues to fall back to existing key-wide spelling.

Private exercise inputs and generated outputs were not added to the repository.
