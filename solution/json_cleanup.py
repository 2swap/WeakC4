"""
Requires Python3.7+ for dictionary ordering.
Cleans up branches.json and steady_states.json.
Specifically, checks the following conditions; if the conditions are not met, generates cleaned_branches.json and cleaned_steady_states.json .
"""

from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
BRANCHES = HERE / "branches.json"
STEADY_STATES = HERE / "steady_states.json"
NEW_BRANCHES = HERE / "cleaned_branches.json"
NEW_STEADY_STATES = HERE / "cleaned_steady_states.json"

def load_json_file(path):
    with open(path, "r") as f:
        return json.load(f)

def write_json_file(path, contents):
    with open(path, "w") as f:
        return json.dump(contents, f, indent=2)

def fixed_key(key):
    """
    return the fixed branches key. for instance,
    4153 -> 4153
    4713 -> 4175f
    4123f -> 4123f
    """
    if key < "4444444": return key
    return str(int("8" * len(key)) - int(key)) + "f"

def unfix_key(key):
    return str(int("8" * (len(key)-1)) - int(key[:-1])) if key.endswith("f") else key

def flip_key(key):
    return key[:-1] if key.endswith("f") else key + "f"

def flip_board(board):
    return [_[::-1] for _ in board]

def branches_ordered(branches):
    new_keys = {fixed_key(key): key for key in branches}
    new_branches = {key: branches[new_keys[key]] for key in new_keys}
    return new_branches

def steady_states_ordering(branches):
    entries = [branches[key] for key in branches]
    steady_states = [entry for entry in entries if not isinstance(entry, str)]
    new_ordering = []
    for _ in steady_states:
        if _ not in new_ordering: new_ordering.append(_)
    return new_ordering

def branches_entry_reordered(branches, ordering):
    return {
        key: branches[key] if isinstance(branches[key], str)
                else ordering.index(branches[key])
        for key in branches
    }

def steady_states_reordered(steady_states, ordering):
    return [steady_states[_] for _ in ordering]

def find_flipped_steady_states(branches):
    entries = [branches[key] for key in branches]
    unseen_steady_states = {entry for entry in entries if not isinstance(entry, str)}
    flipped = set()
    for key in branches:
        if branches[key] in unseen_steady_states:
            unseen_steady_states.remove(branches[key])
            if key.endswith("f"): flipped.add(branches[key])
    return flipped

def flip_steady_state_references(branches, flipped):
    return {
        flip_key(key) if branches[key] in flipped else key: branches[key]
        for key in branches
    }

def flip_steady_states(steady_states, flipped):
    return [flip_board(_) if i in flipped else _ for i, _ in enumerate(steady_states)]

def unfix_branches(branches):
    return {
        unfix_key(key): branches[key]
        for key in branches
    }

def cleanup(branches, steady_states):
    new_branches = branches_ordered(branches)
    new_ordering = steady_states_ordering(new_branches)
    new_branches = branches_entry_reordered(new_branches, new_ordering)
    new_steady_states = steady_states_reordered(steady_states, new_ordering)
    flipped = find_flipped_steady_states(new_branches)
    new_branches = flip_steady_state_references(new_branches, flipped)
    new_steady_states = flip_steady_states(new_steady_states, flipped)
    new_branches = unfix_branches(new_branches)
    return new_branches, new_steady_states

def equal(dict_a, dict_b):
    return dict_a == dict_b and list(dict_a) == list(dict_b)

def main():
    branches = load_json_file(BRANCHES)
    steady_states = load_json_file(STEADY_STATES)
    new_branches, new_steady_states = cleanup(branches, steady_states)
    if not equal(new_branches, branches) or not equal(new_steady_states, steady_states):
        print("Cleaned up! ")
        write_json_file(NEW_BRANCHES, new_branches)
        write_json_file(NEW_STEADY_STATES, new_steady_states)
    else:
        print("Good to go! ")

if __name__ == "__main__":
    main()
