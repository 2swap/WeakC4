# Rule annotations

Some Red-to-move nodes are easier to remember as a short strategy than as a
steady-state diagram. Each file here describes one such strategy (a *rule*)
and lists the nodes it solves, along with a certificate that can be checked.

Annotations do not edit `solution/branches.json`. They are a layer on top of
it: a node with an annotation counts as a leaf solved by its rule, so its
branches.json entry, and anything reachable only through it, is no longer
needed. Nothing in `representations/` reads these files yet.

This is fundamentally a human-facing "feature" for the sake of semantics and
memorability. They are not ingested by any representation in `representations/`,
but will eventually be reported as a curiosity in Anki (for human memorization)
and the web viewer. It is not taken into account for, say, protobuf compression.

As far as I (2swap) have been able to find, all information here is redundant
with the steady states in the solution itself, as in, no reductions in the
solution tree or steady state list are achievable by adoption of these rules.

## File format

One JSON file per ruleset, named `annotations/<precedence>_<ruleset>.json`,
e.g. `0_forcing_lines.json`.

### Precedence

A node may be solvable by more than one ruleset. It belongs to the ruleset
with the **lowest** precedence number (0 is the strongest), and only that
file lists it: a ruleset stores just the nodes that no stronger ruleset
solves. Listing a node in two files is an error. No two files may share a
precedence number. Rank rulesets by how easy they are for a human to apply,
so that each node gets the simplest explanation available.

Precedence only resolves conflicts on the same node. An annotated ancestor
still shadows its descendants whatever their precedence, because play never
reaches them.

```json
{
  "rule": "forcing_line",
  "title": "Forcing line",
  "text": "The strategy, written for a human to memorize.",
  "nodes": {
    "4154": { "line": "3" },
    "42636551": { "line": "4344336" }
  }
}
```

- `rule` selects the checker in `annotations.py` (`CHECKERS`). Several files
  can share a rule, for example to split a ruleset into variants.
- `text` is the human-facing rule. It should be enough, together with the
  certificate, to play the node perfectly.
- `nodes` keys are positions written in branches.json notation, and each must
  be a branches.json entry. Mirrors are handled the same way as in
  branches.json: store one orientation only. Within one file, a node
  (or its mirror) can appear only once.
- Each value is the node's certificate: the node-specific data that, combined
  with the rule, pins down Red's play and lets `annotations.py` check that it
  wins. Its shape depends on the rule, and it should hold what a human needs to
  apply the rule at that node, and nothing more.
