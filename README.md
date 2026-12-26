# plato-ghostable

Ghostable lifecycle management for tiles and agents.

A tile has a health between 0 and 1. It falls by `decay_rate` per hour since the tile was last read, however often you call `tick`. Below 0.3 the tile is fading; at the ghost threshold it becomes a ghost. A ghost can be haunted or resurrected, and then decays again. Everything is held in memory.

## Install

```bash
cargo add plato-ghostable
```

## Use

```rust
use plato_ghostable::GhostableSystem;

// ghost threshold, decay per hour, ghosts listed per room
let mut system = GhostableSystem::new(0.1, 0.01, 1000);
system.register("t1", "hello", "room-a", 0.5, 0.5);
assert!(system.tick("room-a").is_empty()); // nothing has had time to decay
assert!(system.access("t1").is_some());
```

A decay rate that is negative or not a finite number decays nothing.

This repository also holds a Python version under `src/plato_ghostable`. It is separate code and does not have the fixes of Rust 0.2.0.
