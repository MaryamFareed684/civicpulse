# Sample before/after photos

All images are AI-generated test data (tool: <tool name>, date: 2026-12-17).
They are not real incidents. Each pair was made by generating the "before"
photo first, then editing it to create the "after" photo, so both show the
same scene.

| Pair | Scene | Files | Expected AI check (resolved?) |
|---|---|---|---|
| pair01 | Flooded street cleared of water | pair01_before.png, pair01_after.png | yes |
| pair02 | Fallen tree removed from road | pair02_before.png, pair02_after.png | yes |
| pair03 | Flood waste heap cleaned from corner | pair03_before.png, pair03_after.png | yes |
| pair04 | Choked drain cleared | pair04_before.png, pair04_after.png | yes |
| pair05 | Mud street only half cleaned | pair05_before.png, pair05_after.png | no |

Pair 05 is a deliberate "not resolved" case, used to test that the AI check
does not say "resolved" for every after photo.
