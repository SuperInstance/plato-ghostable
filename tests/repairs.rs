use plato_ghostable::{GhostableSystem, TileState};
use std::{thread::sleep, time::Duration};

#[test]
fn a_failed_haunting_is_listed_once_in_the_reef() {
    // Fast enough that a few milliseconds take all the health.
    let mut system = GhostableSystem::new(0.1, 1e12, 2);
    for id in ["a", "b"] {
        system.register(id, "x", "room", 0.5, 0.5);
    }
    sleep(Duration::from_millis(5));
    system.tick("room");
    assert!(system.haunt("b", 0.0));
    sleep(Duration::from_millis(5));
    system.tick("room");

    assert!(system
        .ghosts("room")
        .iter()
        .all(|t| t.state == TileState::Ghost));
    let mut listed = system.afterlife("room").ghosts.clone();
    listed.sort();
    assert_eq!(listed, ["a", "b"]);
}
