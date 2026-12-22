"""Audit all 1,899 MOO 5.0.7 scripts against an instrumented local VM run."""

import argparse
import hashlib
import json
import secrets
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import chain_fixture as chain
import compare_live
import compatibility as audit
import encounter_rules
import generator_fixture as generator
import inventory_fixture
import keyhole_script
import model_fixture
import pilot_fixture as pilot
import ref_fixture
import refute
import rooms_fixture as rooms
import verify_activate
import verify_effects
import verify_locks
import verify_play
import verify_press
import verify_rooms
import verify_saves
import verify_search

ID_DIGEST = "249bb3f86968a67e70293763184b924c0dd68fcd76f0a6926c27e5f912608b98"

# Conditional Set statements run once per matching input. Every other
# statement in the six Ref probes dispatches once per invocation.
REF_SET_HITS = {0x014404FF: 2, 0x014F973C: 3, 0x01508120: 6}


# These records inform specialization of a private native fixture. The
# adapter label is independent of observed original bytecode execution.
ADAPTERS = {
    keyhole_script.ACTIVATE: "keyhole",
    keyhole_script.GET_KEY: "key selection",
    keyhole_script.OPEN: "unlock",
    encounter_rules.PLATE: "plate",
    encounter_rules.SETUP: "creature tables",
    encounter_rules.SPAWN: "spawn and loot",
    encounter_rules.LIVING: "living count",
}


def check_search(stats):
    # Once from the direct opening trial and once from the activation event.
    # First array index matches the switch. Visit a nonmatching activator,
    # advance exactly once, then break on the gate. Break skips EndIf and Loop.
    hits = dict.fromkeys(
        (20, 53, 77, 94, 112, 233, 260, 272, 335, 348, 352, 356, 371, 375, 388), 2
    )
    hits.update({294: 4, 311: 4})
    if stats.entries != 2 or dict(stats.counts) != hits:
        raise ValueError("Unexpected gate search dispatch counts")


def check_event(stats):
    # The key is selected on all four activations. The latch skips the
    # opener on the last, but the branch still reaches its EndIf.
    hits = {16: 4, 49: 4, 66: 3, 118: 4, 122: 4}
    if stats.entries != verify_activate.CASES or dict(stats.counts) != hits:
        raise ValueError("Unexpected activation event dispatch counts")


def check_coverage(scripts, visits):
    ids = b"".join(form.to_bytes(4, "little") for form in scripts)
    if len(scripts) != audit.TOTAL or hashlib.sha256(ids).hexdigest() != ID_DIGEST:
        raise ValueError("Incomplete or unexpected script set")
    if set(visits) != audit.FULL | audit.FRAGMENTS.keys():
        raise ValueError("Incomplete or unexpected VM dispatch set")
    for form, entries in audit.REF_PROBES.items():
        if visits[form].entries != entries:
            raise ValueError(f"Unexpected Ref entry count for {form:08X}")
        expected = {
            offset: REF_SET_HITS.get(form, entries) if op == 0x15 else entries
            for offset, op in scripts[form].ops.items()
            if op not in (0x1D, 0x10)
        }
        if dict(visits[form].counts) != expected:
            raise ValueError(f"Unexpected Ref statement counts for {form:08X}")
    check_search(visits[audit.GET_GATE])
    check_event(visits[audit.ACTIVATE])
    selector = visits[audit.GET_KEY]
    # All branch headers dispatch, even if a prior match skipped the expression.
    # Each key is selected ten more times across the two inventory sweeps.
    # The four activations of the gold switch all take the first branch.
    cases = (
        len(model_fixture.SELECTION) + inventory_fixture.CASES + verify_activate.CASES
    )
    hits = dict.fromkeys((20, 70, 122, 172, 191, 195, 208), cases)
    for key, offset in enumerate((57, 109, 159, 178)):
        hits[offset] = model_fixture.SELECTION.count(key) + 10
    hits[57] += verify_activate.CASES
    if selector.entries != cases or dict(selector.counts) != hits:
        raise ValueError("Unexpected key selector dispatch counts")
    # Forty read-only checks stop on the eight matches before RemoveItem.
    # Six effects probes reach four messages and two stops before PlayGroup.
    opener = visits[audit.OPEN]
    expected = Counter({26: 40, 53: 32, 188: 32, 192: 40, 341: 32, 345: 32, 358: 32})
    expected.update(dict.fromkeys((53, 72, 135, 184, 188, 341, 345, 358), 4))
    expected.update({26: 6, 91: 1, 141: 3, 192: 6, 198: 2, 216: 2})
    # Two gold refusals and a full opening through both animations. The
    # gate command counts at the reference prefix, and XPloaded is zero.
    # The activation event repeats the same three calls with its own key.
    expected.update(
        dict.fromkeys((26, 53, 72, 135, 141, 184, 188, 192, 341, 345, 358), 4)
    )
    expected.update(
        2 * (26, 192, 198, 216, 227, 240, 270, 282, 299, 303, 337, 341, 345, 358)
    )
    cases = (
        inventory_fixture.CASES
        + verify_effects.CASES
        + verify_play.CASES
        + verify_activate.OPENINGS
    )
    if opener.entries != cases or dict(opener.counts) != dict(expected):
        raise ValueError("Unexpected opening function dispatch counts")


def check_bindings(scripts, lines):
    """Check each observed result, including expected refusals and non-functions."""
    bound = {}
    for form, line in zip(sorted(scripts), lines, strict=True):
        if line != f"{form} {int(scripts[form].bindable)}":
            raise ValueError(f"Unexpected binding result for {form:08X}: {line!r}")
        bound[form] = line.endswith(" 1")
    return bound


def game_refs(game, nonce, required=False):
    # Older captures have neither file. A partial capture fails verification.
    if not required and not any(
        (game / name).exists() for name in ("refs.bin", "refs.txt")
    ):
        return False
    if ref_fixture.verify(game, nonce) != sum(audit.REF_PROBES.values()):
        raise ValueError("Incomplete Remastered Ref evidence")
    return True


def game_model(game, nonce, required=False):
    if not required and not any(
        (game / name).exists() for name in ("model.bin", "model.txt")
    ):
        return False
    if model_fixture.verify(game, nonce) != len(model_fixture.SELECTION):
        raise ValueError("Incomplete Remastered model evidence")
    return True


def game_inventory(game, nonce, required=False):
    if not required and not any(
        (game / name).exists() for name in ("inventory.bin", "inventory.txt")
    ):
        return False
    if inventory_fixture.verify(game, nonce) != inventory_fixture.CASES:
        raise ValueError("Incomplete Remastered inventory evidence")
    return True


def separate(name, root, nonce, others):
    for path, token in others:
        if token == nonce or (path and path.resolve() == root.resolve()):
            raise ValueError(f"Use a separate {name} directory and nonce")


def player_capture(name, verifier, root, nonce, required, *others):
    if root is None and nonce is None and not required:
        return False
    if not root or not nonce:
        raise ValueError(f"Provide both --{name} and --{name}-nonce")
    separate(name, root, nonce, others)
    if verifier.verify(root, nonce) != verifier.CASES:
        raise ValueError(f"Incomplete Remastered {name} evidence")
    return True


def game_effects(root, nonce, *, required=False, game=None, game_nonce=None):
    return player_capture(
        "effects", verify_effects, root, nonce, required, (game, game_nonce)
    )


def game_play(
    root,
    nonce,
    *,
    required=False,
    game=None,
    game_nonce=None,
    effects=None,
    effects_nonce=None,
):
    return player_capture(
        "play",
        verify_play,
        root,
        nonce,
        required,
        (game, game_nonce),
        (effects, effects_nonce),
    )


def game_search(args):
    return player_capture(
        "search",
        verify_search,
        args.search,
        args.search_nonce,
        args.require_search,
        (args.game, args.nonce),
        (args.effects, args.effects_nonce),
        (args.play, args.play_nonce),
    )


def game_activate(args):
    return player_capture(
        "activate",
        verify_activate,
        args.activate,
        args.activate_nonce,
        args.require_activate,
        (args.game, args.nonce),
        (args.effects, args.effects_nonce),
        (args.play, args.play_nonce),
        (args.search, args.search_nonce),
    )


def game_press(args):
    return player_capture(
        "press",
        verify_press,
        args.press,
        args.press_nonce,
        args.require_press,
        (args.game, args.nonce),
        (args.effects, args.effects_nonce),
        (args.play, args.play_nonce),
        (args.search, args.search_nonce),
        (args.activate, args.activate_nonce),
    )


def several(args, name, *, saves=()):
    """Return captures that belong to one trial, each separate from the rest."""
    roots, nonces = getattr(args, name), getattr(args, f"{name}_nonces")
    if roots is None and nonces is None and not getattr(args, f"require_{name}"):
        return None
    if not roots or not nonces or not all(nonces):
        raise ValueError(f"Provide both --{name} and --{name}-nonces")
    others = [
        *saves,
        (args.game, args.nonce),
        (args.effects, args.effects_nonce),
        (args.play, args.play_nonce),
        (args.search, args.search_nonce),
        (args.activate, args.activate_nonce),
        (args.press, args.press_nonce),
    ]
    for root, nonce in zip(roots, nonces, strict=True):
        separate(name, root, nonce, others)
        others.append((root, nonce))
    return roots, nonces


def game_saves(args):
    found = several(args, "saves")
    if not found:
        return False
    roots, nonces = found
    if verify_saves.verify(*roots, nonces) != verify_saves.CASES:
        raise ValueError("Incomplete Remastered saves evidence")
    return True


def game_locks(args):
    """Return the number of presses on all four locks and in the endurance run."""
    earlier = zip(args.saves or (), args.saves_nonces or (), strict=True)
    found = several(args, "locks", saves=earlier)
    return verify_locks.verify_all(*found) if found else 0


def opener_results(stats, effects, play):
    # The combined host trace shares offsets across the four suites. The
    # direct trial and the event each contribute two refusals and one opening.
    # Separate their results after verifying each transcript and all hits.
    hits = stats.counts
    opened = hits[282]
    play_cases = verify_play.CASES * opened
    event_cases = verify_activate.OPENINGS if opened > 1 else 0
    messages = hits[91] + hits[141] - (play_cases - opened)
    removed = hits[198] - opened
    return {
        "host_inventory_completed": hits[358] - messages - play_cases,
        "host_inventory_stopped_before_remove": stats.entries - hits[358] - removed,
        "host_effect_cases": messages + removed,
        "host_effect_messages": messages,
        "host_effect_removals": removed,
        "host_effect_returned": messages,
        "host_effect_stopped_before_play_group": hits[216] - hits[227],
        "remastered_effect_cases": verify_effects.CASES if effects else 0,
        "host_play_cases": play_cases - event_cases,
        "host_event_cases": event_cases,
        "host_play_dispatches": hits[227] + hits[282],
        "host_play_opened": opened,
        "remastered_play_cases": verify_play.CASES if play else 0,
    }


def rows(
    scripts,
    visits,
    counts,
    classic,
    bound,
    refs=False,
    model=False,
    *,
    inventory=False,
    effects=False,
    play=False,
    search=False,
    activate=False,
    press=False,
    saves=False,
    locks=0,
):
    if inventory and not model:
        raise ValueError("Inventory evidence requires the same game's model checks")
    if model and not (refs and classic):
        raise ValueError(
            "Model evidence requires the same game's Ref and classic checks"
        )
    for form, script in scripts.items():
        stats = visits.get(form, audit.Visits())
        status = "error" if script.error else "skipped"
        if stats.entries:
            status = "fragment" if form in audit.FRAGMENTS else "full-body"
        gap = script.blocker
        if status == "full-body" and gap == "missing-invocation-context":
            gap = ""
        row = {
            "form": f"{form:08X}",
            "editor_id": script.name,
            "bytes": len(script.code),
            "outer_records": len(script.ops),
            "error": script.error,
            "ref_parameter_slots": script.ref_parameters,
            "leading_ref_commands": {
                position: {"slot": slot, "opcode": f"{opcode:04X}"}
                for position, (slot, opcode) in script.ref_commands.items()
            },
            "host_bound": bound[form],
            "first_static_gap": gap,
            "direct_calls": [f"{i:08X}" for i in sorted(script.calls)],
            "vm": status,
            "private_adapter": ADAPTERS.get(form, ""),
            "entries": stats.entries,
            "dispatches": dict(sorted(stats.counts.items())),
            "classic_top_level_cases": counts.get(form, 0) if classic else 0,
            "remastered_ref_cases": audit.REF_PROBES.get(form, 0) if refs else 0,
            "remastered_model_cases": (
                len(model_fixture.SELECTION) if model and form == audit.GET_KEY else 0
            ),
            "remastered_inventory_cases": (
                inventory_fixture.CASES if inventory and form == audit.OPEN else 0
            ),
        }
        if form == audit.OPEN:
            row.update(opener_results(stats, effects, play))
        if form == audit.GET_GATE:
            row["host_search_cases"] = stats.entries
            row["remastered_search_cases"] = verify_search.CASES if search else 0
        if form == audit.ACTIVATE:
            row["host_activate_cases"] = stats.entries
            row["remastered_activate_cases"] = verify_activate.CASES if activate else 0
            row["remastered_press_cases"] = verify_press.CASES if press else 0
            row["remastered_save_cases"] = verify_saves.CASES if saves else 0
            row["remastered_lock_cases"] = locks
        yield row


def exercise(data, scripts, host, work):
    nonce = secrets.token_hex(16)
    chain.write_private(
        work,
        {
            "nonce.txt": nonce.encode("ascii"),
            "pair.bin": pilot.extract(data),
            "cases.bin": refute.expanded(),
            **chain.extract(data),
            "generator.bin": generator.extract(data),
            "rooms.bin": rooms.extract(data),
            "bindings.bin": ref_fixture.binding_inputs(scripts),
            "refs.bin": ref_fixture.binding_inputs(
                {f: scripts[f] for f in audit.REF_PROBES}
            ),
            "model.bin": ref_fixture.binding_inputs(
                {audit.GET_KEY: scripts[audit.GET_KEY]}
            ),
            "search.bin": ref_fixture.binding_inputs(
                {audit.GET_GATE: scripts[audit.GET_GATE]}
            ),
            "activate.bin": ref_fixture.binding_inputs(
                {f: scripts[f] for f in (audit.GET_KEY, audit.ACTIVATE)}
            ),
            "inventory.bin": ref_fixture.binding_inputs(
                {audit.OPEN: scripts[audit.OPEN]}
            ),
        },
    )
    trace = subprocess.run(
        [host.resolve(), work], check=True, stdout=subprocess.PIPE, encoding="ascii"
    )
    verify_rooms.verify(work, nonce, host=True)
    if verify_activate.verify_host(work, nonce) != verify_activate.CASES:
        raise ValueError("Incomplete host activation evidence")
    return trace.stdout.splitlines()


def validate_game(work, game, nonce, classic, classic_pid):
    for name in ("cases", "pair", "chain", "events", "tunnel", "generator", "rooms"):
        path = f"{name}.bin"
        if (game / path).read_bytes() != (work / path).read_bytes():
            raise ValueError(f"Different game input {path}")
    verify_rooms.verify(game, nonce)
    if compare_live.compare(classic, game, classic_pid, nonce) != 12:
        raise ValueError("Missing live comparison")
    counts = Counter(
        pilot.SIDES if row[2] else pilot.TILE
        for row in refute.read_cases((work / "cases.bin").read_bytes())
    )
    if sum(counts.values()) != 4935:
        raise ValueError("Unexpected top-level case count")
    return counts


def player_evidence(args):
    effects = game_effects(
        args.effects,
        args.effects_nonce,
        required=args.require_effects,
        game=args.game,
        game_nonce=args.nonce,
    )
    play = game_play(
        args.play,
        args.play_nonce,
        required=args.require_play,
        game=args.game,
        game_nonce=args.nonce,
        effects=args.effects,
        effects_nonce=args.effects_nonce,
    )
    return (
        effects,
        play,
        game_search(args),
        game_activate(args),
        game_press(args),
        game_saves(args),
        game_locks(args),
    )


def summarize(args, report, counts, bound):
    return {
        "esp_sha256": pilot.ESP_SHA256,
        "scripts": len(report),
        "vm": dict(Counter(r["vm"] for r in report)),
        "dispatch_source": "host",
        "host_bound": sum(bound.values()),
        "scripts_with_ref_parameters": sum(
            bool(r["ref_parameter_slots"]) for r in report
        ),
        "host_bound_with_ref": sum(
            r["host_bound"] for r in report if r["ref_parameter_slots"]
        ),
        "game_nonce": args.nonce,
        "effects_nonce": args.effects_nonce,
        "play_nonce": args.play_nonce,
        "search_nonce": args.search_nonce,
        "activate_nonce": args.activate_nonce,
        "press_nonce": args.press_nonce,
        "saves_nonces": args.saves_nonces,
        "locks_nonces": args.locks_nonces,
        "classic_pid": args.classic_pid,
        "classic_top_level_cases": sum(counts.values()),
        "remastered_ref_cases": sum(r["remastered_ref_cases"] for r in report),
        "remastered_model_cases": sum(r["remastered_model_cases"] for r in report),
        "remastered_inventory_cases": sum(
            r["remastered_inventory_cases"] for r in report
        ),
        "remastered_effect_cases": sum(
            r.get("remastered_effect_cases", 0) for r in report
        ),
        "remastered_play_cases": sum(r.get("remastered_play_cases", 0) for r in report),
        "remastered_search_cases": sum(
            r.get("remastered_search_cases", 0) for r in report
        ),
        "remastered_activate_cases": sum(
            r.get("remastered_activate_cases", 0) for r in report
        ),
        "remastered_press_cases": sum(
            r.get("remastered_press_cases", 0) for r in report
        ),
        "remastered_save_cases": sum(r.get("remastered_save_cases", 0) for r in report),
        "remastered_lock_cases": sum(r.get("remastered_lock_cases", 0) for r in report),
        "first_static_gaps": dict(
            Counter(
                r["first_static_gap"].split("@")[0]
                for r in report
                if r["first_static_gap"]
            ).most_common()
        ),
    }


def run(args):
    effects, play, search, activate, press, saves, locks = player_evidence(args)
    data = args.esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    scripts = audit.collect(pilot.records(data))
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        trace = exercise(data, scripts, args.host, work)
        bound = check_bindings(
            scripts, (work / "bindings.txt").read_text("ascii").splitlines()
        )
        visited = audit.hits(trace, scripts)
        check_coverage(scripts, visited)
        counts = {}
        refs = False
        model = False
        inventory = False
        if args.game:
            counts = validate_game(
                work, args.game, args.nonce, args.classic, args.classic_pid
            )
            # Each later verifier checks all preceding probes with the same nonce.
            inventory = game_inventory(args.game, args.nonce, args.require_inventory)
            model = inventory or game_model(args.game, args.nonce, args.require_model)
            refs = model or game_refs(args.game, args.nonce, args.require_refs)
    report = list(
        rows(
            scripts,
            visited,
            counts,
            bool(args.game),
            bound,
            refs,
            model,
            inventory=inventory,
            effects=effects,
            play=play,
            search=search,
            activate=activate,
            press=press,
            saves=saves,
            locks=locks,
        )
    )
    if len(report) != audit.TOTAL:
        raise ValueError("Incomplete report")
    summary = summarize(args, report, counts, bound)
    payload = {"summary": summary, "scripts": report}
    chain.write_private(
        args.out,
        {"compatibility.json": (json.dumps(payload, indent=2) + "\n").encode("ascii")},
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "first_static_gaps"}))
    print("Most common static gaps", list(summary["first_static_gaps"].items())[:8])
    return int(any(r["error"] for r in report))


def saves_arguments(parser):
    parser.add_argument(
        "--saves",
        type=Path,
        nargs=2,
        metavar=("FIRST", "SECOND"),
        help="Separate Phase 21 captures of both processes around the saves",
    )
    parser.add_argument(
        "--saves-nonces",
        nargs=2,
        metavar=("N1", "N2"),
        help="Independent launch nonces for --saves",
    )
    parser.add_argument(
        "--require-saves",
        action="store_true",
        help="Require all nine presses via --saves FIRST SECOND --saves-nonces N1 N2",
    )


def locks_arguments(parser):
    names = ("GOLD", "SILVER", "IRON", "BRONZE", "ENDURANCE")
    parser.add_argument(
        "--locks",
        type=Path,
        nargs=5,
        metavar=names,
        help="Separate Phase 22 captures of the four locks and the endurance run",
    )
    parser.add_argument(
        "--locks-nonces",
        nargs=5,
        metavar=tuple(f"N{i}" for i in range(1, 6)),
        help="Independent launch nonces for --locks",
    )
    parser.add_argument(
        "--require-locks",
        action="store_true",
        help="Require all five captures via --locks and --locks-nonces",
    )


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", type=Path, required=True)
    parser.add_argument("--host", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--game", type=Path)
    parser.add_argument("--nonce")
    parser.add_argument("--classic", type=Path)
    parser.add_argument("--classic-pid", type=int)
    parser.add_argument(
        "--require-refs", action="store_true", help="Require Phase 13 game evidence"
    )
    parser.add_argument(
        "--require-model",
        action="store_true",
        help="Require Phase 14 game evidence including Ref probes",
    )
    parser.add_argument(
        "--require-inventory",
        action="store_true",
        help="Require Phase 15 game evidence including model and Ref probes",
    )
    parser.add_argument(
        "--effects",
        type=Path,
        metavar="DIR",
        help="Separate Phase 16 game capture, with or without --game",
    )
    parser.add_argument(
        "--effects-nonce",
        metavar="NONCE",
        help="Nonce for --effects, distinct from --nonce",
    )
    parser.add_argument(
        "--require-effects",
        action="store_true",
        help="Require all six player cases via --effects DIR --effects-nonce NONCE",
    )
    parser.add_argument(
        "--play", type=Path, metavar="DIR", help="Separate Phase 17 PlayGroup capture"
    )
    parser.add_argument(
        "--play-nonce", metavar="NONCE", help="Independent launch nonce for --play"
    )
    parser.add_argument(
        "--require-play",
        action="store_true",
        help="Require all three opening cases via --play DIR --play-nonce NONCE",
    )
    parser.add_argument(
        "--search",
        type=Path,
        metavar="DIR",
        help="Separate Phase 18 gate search capture",
    )
    parser.add_argument(
        "--search-nonce", metavar="NONCE", help="Independent launch nonce for --search"
    )
    parser.add_argument(
        "--require-search",
        action="store_true",
        help="Require a verified search with --search DIR --search-nonce NONCE",
    )
    parser.add_argument(
        "--activate",
        type=Path,
        metavar="DIR",
        help="Separate Phase 19 activation event capture",
    )
    parser.add_argument(
        "--activate-nonce",
        metavar="NONCE",
        help="Independent launch nonce for --activate",
    )
    parser.add_argument(
        "--require-activate",
        action="store_true",
        help="Require all four activations via --activate DIR --activate-nonce NONCE",
    )
    parser.add_argument(
        "--press",
        type=Path,
        metavar="DIR",
        help="Separate Phase 20 capture of engine activations by key press",
    )
    parser.add_argument(
        "--press-nonce", metavar="NONCE", help="Independent launch nonce for --press"
    )
    parser.add_argument(
        "--require-press",
        action="store_true",
        help="Require all four presses via --press DIR --press-nonce NONCE",
    )
    saves_arguments(parser)
    locks_arguments(parser)
    return parser


def main():
    parser = arguments()
    args = parser.parse_args()
    if args.require_refs and not args.game:
        parser.error("--require-refs needs game evidence")
    if args.require_model and not args.game:
        parser.error("--require-model needs game evidence")
    if args.require_inventory and not args.game:
        parser.error("--require-inventory needs game evidence")
    evidence = (args.game, args.nonce, args.classic, args.classic_pid)
    if any(v is not None for v in evidence) and not all(evidence):
        parser.error("Provide all four comparison options or none")
    try:
        return run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
