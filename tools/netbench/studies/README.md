# NetBench studies

Scripts that answer one question from finished run directories. They start nothing and need the standard library only.

| Study | Question |
|---|---|
| `lg-hitreg/` | Why does a netcode lose a Lightning Gun shot? One cause per lost shot |
| `movement/` | How smooth are the other player, the own player and the view, and how well does knockback arrive? |
| `projectiles/` | In which projectile rows is TRUnet not the best netcode? |
| `trust-body/`, `trust-head/` | Which false hit claims does TRUnet accept, and what would refusing them cost? |
| `tus-vs-utcomp/` | Does TRUnet measure the same in TUS and in UTComp? |

`lg-hitreg`, `movement` and `projectiles` were written on 21 December 2026 for v15 (`trunet19`). Pass the newer
netcode with their options.
