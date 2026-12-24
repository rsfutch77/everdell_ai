import json

import pytest

from src.game.data_loader import GameDataLoader
from src.game.desktop import import_recording, initial_state
from src.game.desktopsave import (
    LOG_NAME, DesktopImportError, DesktopNames, load_recording, read_decisions, read_recording, read_table,
)
from src.game.record import PlayerLabel
from src.game.replay import replay
from src.game.types import Season

GAME1 = "data/games/desktop/desktop-game1.json"
LABELS = (PlayerLabel("Gale", "bot", "desktop-ai-2"), PlayerLabel("Squirrel", "human", "experienced"))


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def entity(name, children=(), label=None, **attrs):
    attributes = [{"name": int(k), "value": v} for k, v in attrs.items()]
    if label:
        attributes.append({"name": 10140, "value": {"id": label}})
    return {"entityName": name, "attributes": attributes, "children": list(children)}


def card(key):
    return entity("Playable", label=f"cards.base.{key}.name")


def player(owner, hand, twigs, reserve, season="Winter"):
    return entity("Player", [
        entity("City"), entity("Hand", [card(c) for c in hand]), entity("AchievedEvents"),
        entity("Reserve", [entity("Worker", **{"900090": owner}) for _ in range(reserve)]),
    ], **{"900090": owner, "900030": season, "900010": twigs})


def small_save(first_worker_on="BasicTwigs"):
    """A two-player table at the first human prompt: the AI in seat 0 has placed one worker."""
    board = entity("Board", [
        entity("EverTree", [
            entity("Deck", [card("farm"), card("theater"), card("wife")]),
            entity("LowerBranches", [entity("SpecialEvent", label="specialevents.base.theeverdellgames.name")]),
            entity("UpperBranches", [entity("SpringArea", [entity("Worker", **{"900090": "Turtle"})])]),
        ]),
        entity("Meadow", [card("husband"), card("evertree")]),
        entity("Forest", [entity("ForestLocation", label="L3Berries")]),
        entity(first_worker_on, [entity("Worker", **{"900090": "Turtle"})]),
    ])
    root = entity("Playmat", [player("Turtle", ["judge"], 3, 1), player("Squirrel", ["king", "inn"], 0, 2),
                              board, entity("Discard", [card("fool")])])
    return {"gameID": "g1", "currentState": {"value": {"entities": root}},
            "orderedPlayers": [{"screenName": "Gale", "isHuman": False, "aiLevel": 2},
                               {"screenName": "Squirrel", "isHuman": True, "aiLevel": 0}]}


class TestNames:
    def test_later_printing_names_map_to_engine_cards(self, data):
        names = DesktopNames(data)
        assert names.card_id("cards.base.wife.name") == "WIFE"
        assert names.card_id("Gatherer") == "WIFE" and names.card_id("Harvester") == "HUSBAND"
        assert names.card_id("cards.base.theater.name") == "THEATRE"
        assert names.card_id("Ever Tree") == "EVERTREE"

    def test_renamed_basic_events(self, data):
        names = DesktopNames(data)
        assert names.event_id("events.base.grandtour.name") == "BASIC_THREE_DESTINATION"
        assert names.event_id("specialevents.base.theeverdellgames.name") == "SPECIAL_THE_EVERDELL_GAMES"

    def test_unknown_names_are_refused(self, data):
        names = DesktopNames(data)
        for lookup in (names.card_id, names.event_id, names.location_id):
            with pytest.raises(DesktopImportError):
                lookup("Pearlbrook Bridge")

    def test_every_place_has_a_desktop_name(self, data):
        names = DesktopNames(data)
        assert names.places <= set(names.location.values())

    def test_atoms_of_a_log_response(self, data):
        text = "Source: Worker, Targets: [EntityListTargetResponse L1Twig1Resin1Berry] Source: Player Gale, " \
               "Targets: [EntityListTargetResponse Miner Mole,Harvester]"
        assert DesktopNames(data).atoms(text) == {"FOREST_ONE_TWIG_RESIN_BERRY", "MINER_MOLE", "HUSBAND"}


class TestReadTable:
    def test_reads_hands_piles_and_workers(self, data):
        table = read_table(small_save(), DesktopNames(data))
        gale, squirrel = table.players
        assert gale["hand"] == ["JUDGE"] and gale["resources"] == [3, 0, 0, 0] and gale["reserve"] == 1
        assert gale["deployed"] == ["BASIC_THREE_TWIGS"]  # the worker waiting on the tree is not deployed
        assert squirrel["hand"] == ["KING", "INN"] and squirrel["deployed"] == [] and squirrel["season"] == Season.WINTER
        assert table.deck == ("FARM", "THEATRE", "WIFE") and table.meadow == ("HUSBAND", "EVERTREE")
        assert table.discard == ("FOOL",) and table.forest == ("FOREST_THREE_BERRY",)
        assert table.special_events == ("SPECIAL_THE_EVERDELL_GAMES",)

    def test_initial_state_starts_at_the_human_with_the_deck_in_order(self, data):
        state = initial_state(read_table(small_save(), DesktopNames(data)), current=1)
        assert state.current_player == 1 and state.deck[0] == "FARM"
        assert state.player(0).workers_total == 2 and state.player(0).deployed == ("BASIC_THREE_TWIGS",)

    def test_a_worker_somewhere_unknown_is_refused(self, data):
        with pytest.raises(DesktopImportError):
            read_table(small_save(first_worker_on="Market"), DesktopNames(data))


class TestReadDecisions:
    LOG = "\n".join([
        "x | Log: StartNewMatch",
        "x | Log: [HasExecutionStack] selectingPlayer: Player Gale response: Source: Worker, Targets: "
        "[EntityListTargetResponse BasicTwigs] pendingSelection: [Pending Selection: (BasicResin)]",
        "x | Log: Save complete version: 3 3",
        "x | Log: [HasExecutionStack] selectingPlayer: Player Squirrel response: Source: Inn, Targets: No Targets "
        "pendingSelection: [stuff]",
        "x | Log: Save complete version: 4 4",
        "x | Log: [HasExecutionStack] selectingPlayer: Player Squirrel response: Source: EndGame, Targets: No Targets "
        "pendingSelection: [stuff]",
    ])

    def test_groups_decisions_by_the_save_they_lead_up_to(self):
        groups = read_decisions(self.LOG)
        assert groups[0] == [("Gale", "Source: Worker, Targets: [EntityListTargetResponse BasicTwigs]")]
        assert groups[1] == [("Squirrel", "Source: Inn, Targets: No Targets")]
        assert len(groups) == 3 and "EndGame" in groups[2][0][1]  # after the last save

    def test_only_the_last_match_in_the_log_is_read(self):
        groups = read_decisions("x | Log: Save complete version: 9 9\n" + self.LOG)
        assert len(groups) == 3

    def test_a_folder_reduces_to_a_recording_that_round_trips(self, data, tmp_path):
        for index in range(2):
            (tmp_path / f"save-{index:05d}.json").write_text(json.dumps(small_save()), encoding="utf-8")
        (tmp_path / LOG_NAME).write_text(self.LOG, encoding="utf-8")
        recording = read_recording(tmp_path, data)
        assert recording.human == 1 and len(recording.tables) == 2 and recording.game_id == "g1"
        assert type(recording).from_json(json.loads(json.dumps(recording.to_json()))) == recording


class TestFirstGame:
    """A whole 2-player game against the desktop AI "Gale" (AI level 2), which won 59 to 46."""

    @pytest.fixture(scope="class")
    def parts(self, data):
        return import_recording(data, load_recording(GAME1), "desktop-game1", LABELS)

    def test_every_part_replays_without_divergence(self, parts, data):
        assert [p.record_id for p in parts] == ["desktop-game1-part1", "desktop-game1-part2", "desktop-game1-part3"]
        assert [len(p.steps) for p in parts] == [45, 46, 35]
        for part in parts:
            assert replay(part, data).ok

    def test_the_game_is_cut_at_the_two_unchecked_peddler_trades(self, parts):
        # Save 34: Gale gives 1 berry and takes 2 pebbles. Save 70: Gale gives 4 resources and takes 2 twigs.
        assert "save 34" in parts[0].notes and "save 70" in parts[1].notes
        assert [p.complete for p in parts] == [False, False, True]

    def test_final_scores_match_the_desktop_game(self, parts):
        assert parts[-1].result == {"scores": [59, 46], "winners": [0]}
        assert parts[0].result == {} and parts[1].result == {}
