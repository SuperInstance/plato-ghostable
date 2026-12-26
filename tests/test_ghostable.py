"""Tests for the plato_ghostable package.

The suite is fully deterministic: the package reads wall-clock time through
``plato_ghostable.ghostable.time``, which is replaced by a fake clock so no
test depends on when it runs.
"""
import pytest

from plato_ghostable import (
    AfterlifeReef,
    DecayEvent,
    Ghostable,
    GhostableSystem,
    GhostState,
    GhostTile,
    ResurrectionCondition,
    TileState,
)
from plato_ghostable import ghostable as ghostable_module

START = 1_700_000_000.0


class FakeClock:
    """Deterministic stand-in for the ``time`` module used by the package."""

    def __init__(self, start=START):
        self.value = start

    def time(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds
        return self.value


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Inject a fake clock for every test."""
    fake = FakeClock()
    monkeypatch.setattr(ghostable_module, "time", fake)
    return fake


@pytest.fixture
def system():
    return GhostableSystem()


def register_ghost_candidate(system, clock, tile_id="t1", room="room-a", content="hello"):
    """Register a tile whose health is already below the ghost threshold.

    ``created_at`` is pinned to the current fake time so that no decay is
    applied during the tick that ghosts the tile.
    """
    tile = system.register(tile_id, content, room)
    tile.health = 0.05
    tile.created_at = clock.value
    return tile


# --------------------------------------------------------------------------- #
# registration
# --------------------------------------------------------------------------- #

def test_register_returns_tile_with_defaults(system):
    tile = system.register("t1", "hello", "room-a")
    assert tile.id == "t1"
    assert tile.content == "hello"
    assert tile.room == "room-a"
    assert tile.state is TileState.ALIVE
    assert tile.health == 1.0
    assert tile.original_confidence == 0.5
    assert tile.importance == 0.5
    assert tile.references == 0
    assert tile.resurrection_count == 0
    assert tile.ghosted_at == 0.0
    assert tile.resurrected_at == 0.0
    assert tile.last_accessed == 0.0
    assert tile.haunt_boost == 0.0
    assert tile.metadata == {}


def test_register_uses_system_threshold_and_decay_rate():
    system = GhostableSystem(ghost_threshold=0.25, decay_rate=0.5)
    tile = system.register("t1", "hello", "room-a")
    assert tile.ghost_threshold == 0.25
    assert tile.decay_rate == 0.5


def test_register_stores_confidence_and_importance(system):
    tile = system.register("t1", "hello", "room-a", confidence=0.9, importance=0.25)
    assert tile.original_confidence == 0.9
    assert tile.importance == 0.25


def test_register_defaults_room_to_empty_string(system):
    tile = system.register("t1", "hello")
    assert tile.room == ""


def test_register_replaces_existing_tile(system):
    system.register("t1", "first", "room-a")
    tile = system.register("t1", "second", "room-b")
    assert tile.content == "second"
    assert system.stats["tiles"] == 1


def test_register_uses_injected_clock_for_created_at(system, clock):
    tile = system.register("t1", "hello", "room-a")
    assert tile.created_at == clock.value


# --------------------------------------------------------------------------- #
# access / references
# --------------------------------------------------------------------------- #

def test_access_unknown_tile_returns_none(system):
    assert system.access("nope") is None


def test_access_boosts_health_and_records_timestamp(system, clock):
    tile = system.register("t1", "hello", "room-a")
    tile.health = 0.5
    clock.advance(60)
    accessed = system.access("t1")
    assert accessed is tile
    assert tile.health == pytest.approx(0.55)
    assert tile.last_accessed == clock.value


def test_access_caps_health_at_one(system):
    tile = system.register("t1", "hello", "room-a")
    tile.health = 0.98
    system.access("t1")
    assert tile.health == 1.0


def test_access_does_not_boost_ghost_tile(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    tile = system.access("t1")
    assert tile is not None
    assert tile.state is TileState.GHOST
    assert tile.health == pytest.approx(0.05)
    assert tile.last_accessed == 0.0


def test_access_does_not_boost_expired_tile(system, clock):
    tile = system.register("t1", "hello", "room-a")
    system.expire("t1")
    system.access("t1")
    assert tile.state is TileState.EXPIRED
    assert tile.health == 0.0


def test_add_reference_increments_count_and_boosts_health(system):
    tile = system.register("t1", "hello", "room-a")
    tile.health = 0.5
    system.add_reference("t1")
    assert tile.references == 1
    assert tile.health == pytest.approx(0.52)


def test_add_reference_caps_health_at_one(system):
    tile = system.register("t1", "hello", "room-a")
    system.add_reference("t1")
    assert tile.health == 1.0


def test_add_reference_for_unknown_tile_is_noop(system):
    system.add_reference("nope")
    assert system.stats["tiles"] == 0


def test_remove_reference_decrements_count(system):
    tile = system.register("t1", "hello", "room-a")
    system.add_reference("t1")
    system.add_reference("t1")
    system.remove_reference("t1")
    assert tile.references == 1


def test_remove_reference_never_goes_below_zero(system):
    tile = system.register("t1", "hello", "room-a")
    system.remove_reference("t1")
    assert tile.references == 0


def test_remove_reference_for_unknown_tile_is_noop(system):
    system.remove_reference("nope")
    assert system.stats["tiles"] == 0


# --------------------------------------------------------------------------- #
# decay tick
# --------------------------------------------------------------------------- #

def test_tick_ghosts_tile_below_threshold(system, clock):
    tile = register_ghost_candidate(system, clock)
    events = system.tick("room-a")
    assert tile.state is TileState.GHOST
    assert tile.ghosted_at == clock.value
    assert len(events) == 1


def test_tick_emits_ghost_event(system, clock):
    register_ghost_candidate(system, clock)
    event = system.tick("room-a")[0]
    assert event.tile_id == "t1"
    assert event.room == "room-a"
    assert event.from_state is TileState.ALIVE
    assert event.to_state is TileState.GHOST
    assert event.reason == "health below threshold"
    assert event.health == pytest.approx(0.05)
    assert event.timestamp == clock.value


def test_tick_moves_alive_tile_to_fading_without_event(system, clock):
    tile = system.register("t1", "hello", "room-a")
    tile.health = 0.2
    tile.created_at = clock.value
    events = system.tick("room-a")
    assert tile.state is TileState.FADING
    assert events == []


def test_tick_applies_decay_rate_per_hour(system, clock):
    tile = system.register("t1", "hello", "room-a")
    tile.created_at = clock.value - 3600
    system.tick("room-a")
    assert tile.health == pytest.approx(0.99)
    assert tile.state is TileState.ALIVE


def test_tick_measures_decay_from_last_access(system, clock):
    tile = system.register("t1", "hello", "room-a")
    tile.created_at = clock.value - 100_000
    tile.last_accessed = clock.value - 3600
    system.tick("room-a")
    assert tile.health == pytest.approx(0.99)


def test_tick_only_affects_the_requested_room(system, clock):
    other = register_ghost_candidate(system, clock, tile_id="t2", room="room-b")
    system.tick("room-a")
    assert other.state is TileState.ALIVE
    assert other.health == pytest.approx(0.05)


def test_tick_without_room_processes_every_room(system, clock):
    tile = register_ghost_candidate(system, clock, room="room-b")
    system.tick()
    assert tile.state is TileState.GHOST


def test_tick_skips_ghost_and_expired_tiles(system, clock):
    register_ghost_candidate(system, clock, tile_id="t1")
    system.tick("room-a")
    expired = system.register("t2", "other", "room-a")
    system.expire("t2")
    events = system.tick("room-a")
    assert events == []
    assert expired.state is TileState.EXPIRED


def test_tick_does_not_decay_below_zero(system, clock):
    tile = system.register("t1", "hello", "room-a")
    tile.created_at = clock.value - 10_000_000
    system.tick("room-a")
    assert tile.health == 0.0
    assert tile.state is TileState.GHOST


# --------------------------------------------------------------------------- #
# afterlife reef
# --------------------------------------------------------------------------- #

def test_ghost_is_recorded_in_the_afterlife_reef(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    reef = system.afterlife("room-a")
    assert reef.ghosts == ["t1"]
    assert reef.oldest_ghost == clock.value


def test_reef_evicts_the_oldest_ghost_when_full(system, clock):
    system.afterlife("room-a").capacity = 2
    for index in range(3):
        register_ghost_candidate(system, clock, tile_id=f"t{index}")
    system.tick("room-a")
    assert system.afterlife("room-a").ghosts == ["t1", "t2"]


def test_afterlife_creates_reef_on_demand(system):
    reef = system.afterlife("room-a")
    assert isinstance(reef, AfterlifeReef)
    assert reef.room == "room-a"
    assert reef.ghosts == []
    assert reef.capacity == 1000
    assert reef.oldest_ghost == 0.0


def test_afterlife_returns_the_same_reef_for_a_room(system):
    assert system.afterlife("room-a") is system.afterlife("room-a")


# --------------------------------------------------------------------------- #
# haunting
# --------------------------------------------------------------------------- #

def test_haunt_marks_a_ghost_as_haunting(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    assert system.haunt("t1", 0.5) is True
    tile = system.access("t1")
    assert tile.state is TileState.HAUNTING
    assert tile.haunt_boost == 0.5


def test_haunt_uses_the_default_boost(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    system.haunt("t1")
    assert system.access("t1").haunt_boost == 0.2


def test_haunt_rejects_a_live_tile(system):
    system.register("t1", "hello", "room-a")
    assert system.haunt("t1") is False


def test_haunt_rejects_an_unknown_tile(system):
    assert system.haunt("nope") is False


def test_haunt_boost_restores_health_and_resurrects(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    system.haunt("t1", 1.0)
    events = system.tick("room-a")
    tile = system.access("t1")
    assert tile.state is TileState.RESURRECTED
    assert tile.health == pytest.approx(1.05)
    assert tile.resurrection_count == 1
    assert tile.resurrected_at == clock.value
    assert events[0].reason == "haunting restored health"
    assert events[0].from_state is TileState.HAUNTING
    assert events[0].to_state is TileState.RESURRECTED


def test_haunt_boost_fades_on_every_tick(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    system.haunt("t1", 0.2)
    system.tick("room-a")
    assert system.access("t1").haunt_boost == pytest.approx(0.195)
    system.tick("room-a")
    assert system.access("t1").haunt_boost == pytest.approx(0.19)


# --------------------------------------------------------------------------- #
# resurrect / expire
# --------------------------------------------------------------------------- #

def test_resurrect_restores_a_ghost(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    assert system.resurrect("t1", 0.9) is True
    tile = system.access("t1")
    assert tile.state is TileState.RESURRECTED
    assert tile.health == 0.9
    assert tile.resurrection_count == 1
    assert tile.resurrected_at == clock.value


def test_resurrect_removes_the_tile_from_the_afterlife(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    system.resurrect("t1")
    assert system.afterlife("room-a").ghosts == []


def test_resurrect_rejects_a_live_tile(system):
    system.register("t1", "hello", "room-a")
    assert system.resurrect("t1") is False
    assert system.access("t1").state is TileState.ALIVE


def test_resurrect_rejects_an_unknown_tile(system):
    assert system.resurrect("nope") is False


def test_expire_marks_the_tile_as_expired(system):
    tile = system.register("t1", "hello", "room-a")
    assert system.expire("t1") is True
    assert tile.state is TileState.EXPIRED
    assert tile.health == 0.0


def test_expire_rejects_an_unknown_tile(system):
    assert system.expire("nope") is False


# --------------------------------------------------------------------------- #
# ghost queries
# --------------------------------------------------------------------------- #

def test_ghosts_lists_ghost_and_haunting_tiles(system, clock):
    register_ghost_candidate(system, clock, tile_id="t1")
    register_ghost_candidate(system, clock, tile_id="t2")
    system.tick("room-a")
    system.haunt("t2")
    assert {tile.id for tile in system.ghosts()} == {"t1", "t2"}


def test_ghosts_filters_by_room(system, clock):
    register_ghost_candidate(system, clock, tile_id="t1", room="room-a")
    register_ghost_candidate(system, clock, tile_id="t2", room="room-b")
    system.tick()
    assert [tile.id for tile in system.ghosts("room-b")] == ["t2"]


def test_ghosts_ignores_non_ghost_tiles(system):
    system.register("t1", "hello", "room-a")
    assert system.ghosts() == []


# --------------------------------------------------------------------------- #
# resurrection rules
# --------------------------------------------------------------------------- #

def test_add_resurrection_rule_records_the_rule(system):
    system.add_resurrection_rule("reference", lambda tiles, room: [])
    assert system.stats["resurrection_rules"] == 1


def test_add_resurrection_rule_rejects_an_unknown_condition(system):
    with pytest.raises(ValueError):
        system.add_resurrection_rule("bogus", lambda tiles, room: [])


def test_resurrection_rule_resurrects_a_ghost(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    system.add_resurrection_rule("reference", lambda tiles, room: ["t1"])
    events = system.tick("room-a")
    tile = system.access("t1")
    assert tile.state is TileState.RESURRECTED
    assert tile.health == 0.6
    assert tile.resurrection_count == 1
    assert tile.resurrected_at == clock.value
    assert events[0].reason == "reference"
    assert events[0].from_state is TileState.GHOST


def test_resurrection_rule_ignores_tiles_that_are_not_ghosts(system):
    system.register("t1", "hello", "room-a")
    system.add_resurrection_rule("manual", lambda tiles, room: ["t1"])
    assert system.tick("room-a") == []
    assert system.access("t1").state is TileState.ALIVE


def test_resurrection_rule_failure_does_not_break_the_tick(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")

    def exploding_rule(tiles, room):
        raise RuntimeError("boom")

    system.add_resurrection_rule("manual", exploding_rule)
    assert system.tick("room-a") == []
    assert system.access("t1").state is TileState.GHOST


# --------------------------------------------------------------------------- #
# decay log and stats
# --------------------------------------------------------------------------- #

def test_decay_log_returns_events_in_chronological_order(system, clock):
    for index in range(3):
        register_ghost_candidate(system, clock, tile_id=f"t{index}")
    system.tick("room-a")
    assert [event.tile_id for event in system.decay_log()] == ["t0", "t1", "t2"]


def test_decay_log_respects_the_limit(system, clock):
    for index in range(3):
        register_ghost_candidate(system, clock, tile_id=f"t{index}")
    system.tick("room-a")
    assert [event.tile_id for event in system.decay_log(2)] == ["t1", "t2"]


def test_decay_log_with_zero_limit_is_empty(system, clock):
    register_ghost_candidate(system, clock)
    system.tick("room-a")
    assert system.decay_log(0) == []


def test_stats_counts_tiles_and_states(system, clock):
    register_ghost_candidate(system, clock, tile_id="t1")
    system.register("t2", "other", "room-a")
    system.tick("room-a")
    stats = system.stats
    assert stats["tiles"] == 2
    assert stats["states"] == {"ghost": 1, "alive": 1}
    assert stats["afterlife_rooms"] == 1
    assert stats["resurrection_rules"] == 0
    assert stats["decay_events"] == 1


def test_stats_counts_afterlife_rooms_and_rules(system):
    system.afterlife("room-a")
    system.afterlife("room-b")
    system.add_resurrection_rule("scheduled", lambda tiles, room: [])
    stats = system.stats
    assert stats["afterlife_rooms"] == 2
    assert stats["resurrection_rules"] == 1


# --------------------------------------------------------------------------- #
# data types
# --------------------------------------------------------------------------- #

def test_tile_state_values():
    assert [state.value for state in TileState] == [
        "alive",
        "fading",
        "ghost",
        "haunting",
        "resurrected",
        "afterlife",
        "expired",
    ]


def test_resurrection_condition_values():
    assert [condition.value for condition in ResurrectionCondition] == [
        "manual",
        "reference",
        "importance",
        "scheduled",
        "threshold",
    ]


def test_ghost_state_is_an_alias_of_tile_state():
    assert GhostState is TileState
    assert GhostState.GHOST is TileState.GHOST


def test_ghost_tile_defaults_use_the_injected_clock(clock):
    tile = GhostTile("t1", "hello")
    assert tile.state is TileState.ALIVE
    assert tile.health == 1.0
    assert tile.created_at == clock.value
    assert tile.metadata == {}


def test_afterlife_reef_defaults():
    reef = AfterlifeReef(room="room-a")
    assert reef.ghosts == []
    assert reef.capacity == 1000
    assert reef.oldest_ghost == 0.0


def test_decay_event_defaults_use_the_injected_clock(clock):
    event = DecayEvent("t1", "room-a", TileState.ALIVE, TileState.GHOST, 0.0)
    assert event.timestamp == clock.value
    assert event.reason == ""


def test_ghost_tile_satisfies_the_ghostable_protocol():
    assert isinstance(GhostTile("t1", "hello"), Ghostable)


def test_plain_object_does_not_satisfy_the_ghostable_protocol():
    assert not isinstance(object(), Ghostable)


@pytest.mark.parametrize(
    "state,is_ghost,is_alive,can_resurrect",
    [
        (TileState.ALIVE, False, True, False),
        (TileState.FADING, False, True, False),
        (TileState.GHOST, True, False, True),
        (TileState.HAUNTING, True, False, False),
        (TileState.RESURRECTED, False, False, False),
        (TileState.AFTERLIFE, False, False, True),
        (TileState.EXPIRED, False, False, False),
    ],
)
def test_ghost_tile_predicates(state, is_ghost, is_alive, can_resurrect):
    tile = GhostTile("t1", "hello", state=state)
    assert tile.is_ghost() is is_ghost
    assert tile.is_alive() is is_alive
    assert tile.can_resurrect() is can_resurrect
