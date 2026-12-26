# Changelog

## 0.2.1

- A haunting that ends as a ghost again is listed in the reef once. Before, it was listed twice and could push another ghost out.

## 0.2.0

- Health now falls by the time that has passed, once. Before, every `tick` took off the whole time again. `GhostTile` has a new field `decayed_at`.
- The reef capacity given to `new` is used (0 lists none).
- A haunting that does not restore health ends as a ghost again; `haunt` adds its boost once.
- Resurrected tiles decay again.
- `add_resurrection_rule` returns a `Result` instead of panicking on an unknown condition.
- A decay rate that is negative or not finite takes nothing off; `haunt` and `resurrect` refuse values out of range.
- `ghosts` is listed in id order. README shows the Rust install and use.
