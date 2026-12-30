#!/usr/bin/env python3
"""Build the "2swap's Connect 4" Anki deck from solution/.
Reads solution/branches.json and solution/steady_states.json directly, and the
steady states' names from steady_state_names.json next to this script.
"""
import html
import json
import random
import requests
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOLUTION_DIR = HERE.parent.parent / "solution"
BRANCHES = SOLUTION_DIR / "branches.json"
STEADY_STATES = SOLUTION_DIR / "steady_states.json"
STEADY_STATE_NAMES = HERE / "steady_state_names.json"

sys.path.insert(0, str(SOLUTION_DIR))
import validate_solution as solution  # noqa: E402

deck_name = "2swap's Connect 4"
branch_model_name = deck_name
entry_model_name = deck_name + " Steady State Entry"
leaf_model_name = deck_name + " Leaf"

# Note types the deck's cards use, built from the templates in this directory.
# The template is named "Card 1" to match the note types in the published deck,
# so updating an imported copy replaces its templates in place.
note_types = [
    {
        "name": branch_model_name,
        "fields": ["Setup", "Move"],
        "front": "Connect4_front.html",
        "back": "Connect4_back.html",
    },
    {
        # Steady States and Full-Game Practice: type in a whole diagram.
        "name": entry_model_name,
        "fields": ["Setup", "Name", "Diagram"],
        "front": "Connect4Steady_front.html",
        "back": "Connect4Steady_back.html",
    },
    {
        "name": leaf_model_name,
        "fields": ["Position", "Name", "Diagram"],
        "front": "Connect4Leaf_front.html",
        "back": "Connect4Leaf_back.html",
    },
]
card_css = HERE / "Connect4.css"

def anki_connect(action, params={}):
    try:
        if params is None:
            params = []
        request = json.dumps({"action": action, "version": 6, "params": params})
        response = requests.post("http://localhost:8765", data=request)
        resp_json = response.json()
        if 'error' in resp_json and resp_json['error']:
            print("AnkiConnect Error: " + str(resp_json['error']))
        return resp_json
    except requests.ConnectionError:
        sys.exit("AnkiConnect is not running. Please turn it on.")

def create_anki_deck(deck):
    anki_connect("createDeck", { "deck": deck } )

def sync_notes(deck, model, cards):
    """Add each card (a dict of fields) to the deck, or update the note already
    there with the same first field. Updating in place keeps review history, so
    a steady state can be renamed without resetting its cards. Notes that no
    longer match any card are reported, never deleted."""
    create_anki_deck(deck)
    key_field = next(iter(cards[0]))
    ids = anki_connect("findNotes", { "query": f'"deck:{deck}" "note:{model}"' } )["result"] or []
    infos = anki_connect("notesInfo", { "notes": ids } )["result"] or []
    existing = {info["fields"][key_field]["value"]: info for info in infos}

    new, updates = [], []
    for card in cards:
        info = existing.pop(card[key_field], None)
        if info is None:
            new.append({
                "deckName": deck,
                "modelName": model,
                "fields": card,
                "options": { "allowDuplicate": False },
            })
        elif any(info["fields"][name]["value"] != value for name, value in card.items()):
            updates.append({ "action": "updateNoteFields", "version": 6, "params": {
                "note": { "id": info["noteId"], "fields": card } } })

    added = (anki_connect("addNotes", { "notes": new } )["result"] or []) if new else []
    if updates:
        for result in anki_connect("multi", { "actions": updates } )["result"] or []:
            if isinstance(result, dict) and result.get("error"):
                print("AnkiConnect Error: " + str(result["error"]))
    print(f"{deck}: {sum(note is not None for note in added)} of {len(new)} new cards added, "
          f"{len(updates)} updated, {len(cards) - len(new) - len(updates)} unchanged.")
    if existing:
        print(f"  {len(existing)} cards are no longer part of the deck. Delete them by hand if you like.")

def order_new_cards(deck, model, cards):
    """Put the deck's unstudied cards in the order of the given list. Anki
    shuffles cards as they are added if the deck's options say so. Cards that
    have been studied, suspended or buried are left alone."""
    key_field = next(iter(cards[0]))
    order = {card[key_field]: i for i, card in enumerate(cards)}
    ids = anki_connect("findCards", {
        "query": f'"deck:{deck}" "note:{model}" is:new -is:suspended -is:buried' } )["result"] or []
    infos = [info for info in anki_connect("cardsInfo", { "cards": ids } )["result"] or []
             if info["fields"][key_field]["value"] in order]
    if not infos:
        return
    infos.sort(key=lambda info: order[info["fields"][key_field]["value"]])
    # Only AnkiConnect's JSON-RPC interface can move new cards.
    response = requests.post("http://localhost:8765/api/v1", json={
        "jsonrpc": "2.0", "id": 1, "method": "scheduling.repositionNewCards",
        "params": { "cardIds": [str(info["cardId"]) for info in infos], "startingFrom": 1 } }).json()
    if response.get("error"):
        print("  Could not put new cards in order: " + str(response["error"]))
    else:
        print(f"  {len(infos)} new cards put in order.")

def build_note_types():
    print("Building note types...")
    existing = anki_connect("modelNames")["result"]
    css = card_css.read_text()
    for note_type in note_types:
        template = {
            "Front": (HERE / note_type["front"]).read_text(),
            "Back": (HERE / note_type["back"]).read_text(),
        }
        if note_type["name"] in existing:
            anki_connect("updateModelTemplates", { "model": {
                "name": note_type["name"],
                "templates": { "Card 1": template },
            } } )
            anki_connect("updateModelStyling", { "model": {
                "name": note_type["name"],
                "css": css,
            } } )
            print(f"Updated note type {note_type['name']}.")
        else:
            anki_connect("createModel", {
                "modelName": note_type["name"],
                "inOrderFields": note_type["fields"],
                "css": css,
                "isCloze": False,
                "cardTemplates": [dict(Name="Card 1", **template)],
            } )
            print(f"Created note type {note_type['name']}.")

def _branches_depth_first(branches):
    """The branch positions in depth-first order: each line is followed to its
    end, taking Yellow's replies from left to right, before backing up."""
    stored = {_canon(solution.board_key(position)): position for position, move in branches.items()
              if not solution.is_steady_state_entry(move)}
    ordered = []

    def visit(position):
        ordered.append(position)
        position += branches[position]
        for col in _legal_columns(solution.board_from_position(position)):
            child = stored.pop(_canon(solution.board_key(position + str(col + 1))), None)
            if child is not None:
                visit(child)

    visit(stored.pop(_canon(solution.board_key(""))))
    return ordered

def build_branches():
    print("Building branch cards...")
    branches = json.loads(BRANCHES.read_text())
    cards = [{"Setup": "learn:" + position, "Move": branches[position]}
             for position in _branches_depth_first(branches)]
    sync_notes(deck_name + "::1. Branches", branch_model_name, cards)
    order_new_cards(deck_name + "::1. Branches", branch_model_name, cards)

def load_named_steady_states():
    """The (name, diagram) of each steady state, by index. The names file lists
    one name per steady state, in the same order as steady_states.json."""
    diagrams = [",".join(diagram) for diagram in json.loads(STEADY_STATES.read_text())]
    names = [name.strip() for name in json.loads(STEADY_STATE_NAMES.read_text())]
    if len(names) != len(diagrams):
        sys.exit(f"{STEADY_STATE_NAMES.name} has {len(names)} names for {len(diagrams)} steady states.")
    owners = {}
    for i, name in enumerate(names):
        if not name:
            sys.exit(f"{STEADY_STATE_NAMES.name} has no name for steady state {i}.")
        other = owners.setdefault(name.casefold(), i)
        if other != i:
            sys.exit(f"Steady states {other} and {i} are both named {name!r}.")
    return [(html.escape(name, quote=False), diagram) for name, diagram in zip(names, diagrams)]

def build_steady_states():
    print("Building steady state cards...")
    # The steady states that solve the most leaves come first.
    uses = Counter(filter(solution.is_steady_state_entry, json.loads(BRANCHES.read_text()).values()))
    steady_states = load_named_steady_states()
    cards = []
    for index in sorted(range(len(steady_states)), key=lambda index: (-uses[index], index)):
        name, diagram = steady_states[index]
        cards.append({"Setup": "steady:" + diagram, "Name": name, "Diagram": diagram})
    sync_notes(deck_name + "::3. Steady States", entry_model_name, cards)
    order_new_cards(deck_name + "::3. Steady States", entry_model_name, cards)

def build_leaves():
    print("Building leaf cards...")
    branches = json.loads(BRANCHES.read_text())
    steady_states = load_named_steady_states()
    cards = []
    for position, index in branches.items():
        if solution.is_steady_state_entry(index):
            name, diagram = steady_states[index]
            cards.append({"Position": position, "Name": name, "Diagram": diagram})
    cards.sort(key=lambda card: (len(card["Position"]), card["Position"]))
    sync_notes(deck_name + "::4. Leaves", leaf_model_name, cards)

def _mirror_key(key):
    return tuple(row[::-1] for row in key)

def _mirror_sequence(seq):
    return "".join(str(8 - int(move)) for move in seq)

def _canon(key):
    """A board, canonicalized up to mirroring, matching how
    branches.json/steady_states.json dedupe boards."""
    mkey = _mirror_key(key)
    return key if key <= mkey else mkey

def _legal_columns(board):
    return [c for c in range(solution.COLS) if solution.col_height(board, c) < solution.ROWS]

def _build_lookup(branches):
    red = {solution.board_key(position): move for position, move in branches.items()
           if not solution.is_steady_state_entry(move)}
    leaves = {solution.board_key(position) for position, index in branches.items()
              if solution.is_steady_state_entry(index)}

    def red_lookup(key):
        if key in red:
            return red[key]
        mirror_move = red.get(_mirror_key(key))
        return None if mirror_move is None else str(8 - int(mirror_move))

    def is_leaf(key):
        return key in leaves or _mirror_key(key) in leaves

    return red_lookup, is_leaf

def _walk_forced(position, red_lookup, is_leaf):
    """Advance through Red's committed moves (and Yellow's already-decided
    reply, if any, from where this is called) until either the line ends or
    Yellow faces a real decision.

    Returns ('end', sequence) once a steady state is reached, ('win', sequence)
    if Yellow's last move let Red connect four immediately, or
    ('yellow', (position, key)) at the next point Yellow has to choose a
    column.

    A line that reaches a steady state always ends on Yellow's move - Yellow
    is the one who walks into the leaf. That move is auto-played by the
    computer during practice, never clicked by the user, so keeping it
    distinguishes nothing: two lines that agree on every Red decision and
    differ only in which leaf Yellow's last move happened to land on (e.g.
    "4151" vs "4152") would otherwise produce two cards quizzing the exact
    same clicks. Trimming it collapses such pairs into one.
    """
    while True:
        key = solution.board_key(position)
        if len(position) % 2 == 0:
            if is_leaf(key):
                return 'end', position[:-1]
            move = red_lookup(key)
            if move is not None:
                position += move
                continue
            board = solution.board_from_position(position)
            win_col = next(c for c in range(solution.COLS) if solution._red_wins_now(board, c))
            return 'win', position + str(win_col + 1)
        return 'yellow', (position, key)

def _build_practice_sequences(red_lookup, is_leaf, rng):
    """Every practice line needed for full "high coverage" of Yellow's
    decisions: each reachable board (up to mirroring) is expanded into its
    legal Yellow replies exactly once. A reply that leads to a board already
    expanded elsewhere - a transposition - doesn't need expanding again, since
    its own replies are already covered by that earlier expansion; the line
    through it simply ends there (right after Red's own last move, itself a
    natural stopping point).

    Lines where Yellow simply blunders into an immediate Red connection are
    dropped: punishing them takes no knowledge of the solution."""
    fully_expanded = set()
    sequences = []

    def cover(position, key):
        fully_expanded.add(_canon(key))
        board = solution.board_from_position(position)
        cols = _legal_columns(board)
        rng.shuffle(cols)
        for col in cols:
            kind, val = _walk_forced(position + str(col + 1), red_lookup, is_leaf)
            if kind == 'win':
                continue
            if kind == 'end':
                sequences.append(val)
            else:
                ypos, ykey = val
                if _canon(ykey) in fully_expanded:
                    sequences.append(ypos)
                else:
                    cover(ypos, ykey)

    kind, val = _walk_forced("", red_lookup, is_leaf)
    if kind == 'end':
        sequences.append(val)
    else:
        ypos, ykey = val
        cover(ypos, ykey)
    return sequences

def build_practice():
    print("Building practice cards...")
    branches = json.loads(BRANCHES.read_text())
    red_lookup, is_leaf = _build_lookup(branches)

    sequences = sorted(set(_build_practice_sequences(red_lookup, is_leaf, random.Random(42))))
    # A line that is a proper prefix of another line (or of its mirror image)
    # quizzes nothing the longer one doesn't, so drop it.
    sequences = [seq for seq in sequences
                 if not any(len(other) > len(seq) and
                            (other.startswith(seq) or _mirror_sequence(other).startswith(seq))
                            for other in sequences)]

    sync_notes(deck_name + "::2. Opening Practice", branch_model_name,
               [{"Setup": "practice:" + seq, "Move": ""} for seq in sequences])

def _walk_games(red_lookup, either_side):
    """Every oriented board reachable from the start by Red's committed moves,
    mapped to all the (previous board, moves) that lead to it. On a symmetric
    board Red's move is equally good mirrored: either_side follows both."""
    start = solution.board_key("")
    parents = {start: []}
    frontier = [(start, "")]
    while frontier:
        next_frontier = []
        for key, position in frontier:
            move = red_lookup(key)
            if move is None:
                continue  # a leaf, or Red wins on the spot
            red_moves = {move}
            if either_side and key == _mirror_key(key):
                red_moves.add(_mirror_sequence(move))
            for red_move in sorted(red_moves):
                board = solution.board_from_position(position + red_move)
                for col in _legal_columns(board):
                    moves = red_move + str(col + 1)
                    child = solution.board_key(position + moves)
                    if child not in parents:
                        parents[child] = []
                        next_frontier.append((child, position + moves))
                    parents[child].append((key, moves))
        frontier = next_frontier
    return parents

def _build_full_games(branches, red_lookup, rng):
    """One game per leaf, as {leaf position: move sequence}.

    Every game ends on the leaf in the orientation branches.json stores it, so
    its diagram applies unmirrored. A few leaves are only reached that way if
    Red plays the mirror image of the committed move on a symmetric board."""
    start = solution.board_key("")
    committed = _walk_games(red_lookup, either_side=False)
    mirrored = _walk_games(red_lookup, either_side=True)
    games = {}
    for position, index in branches.items():
        if not solution.is_steady_state_entry(index):
            continue
        key = solution.board_key(position)
        parents = committed if key in committed else mirrored
        if key not in parents:
            sys.exit(f"No game reaches leaf {position} in its stored orientation.")
        sequence = ""
        while key != start:
            key, moves = rng.choice(parents[key])
            sequence = moves + sequence
        games[position] = sequence
    return games

def build_full_games():
    print("Building full-game practice cards...")
    branches = json.loads(BRANCHES.read_text())
    steady_states = load_named_steady_states()
    red_lookup, _ = _build_lookup(branches)
    cards = []
    for position, sequence in _build_full_games(branches, red_lookup, random.Random(42)).items():
        name, diagram = steady_states[branches[position]]
        cards.append({"Setup": "game:" + sequence, "Name": name, "Diagram": diagram})
    sync_notes(deck_name + "::5. Full-Game Practice", entry_model_name, cards)

def build_instructions():
    print("Building instructions...")
    sync_notes(deck_name + "::0. Instructions", "Basic", [{
        "Front": "Turn the card to see how to use this deck!",
        "Back": (HERE / "InstructionCard.html").read_text(),
    }])

build_note_types()
build_instructions()
build_branches()
build_practice()
build_steady_states()
build_leaves()
build_full_games()
