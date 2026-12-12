# Crafting plugin: design (2026-12-12)

## Why

The game's Setup and Combine screens make crafting slow and opaque. Getting anything done takes a long string of button presses: pick, confirm, back out, pick again. Worse, the game never tells you what you can make, so players fall back on decades-old guide tables. The owner wants a plugin that makes crafting fundamentally better, not just a recipe list.

**Success:** a player never needs a guide to know what they can make or how to get there. A whole route, several combines long, is crafted in a few presses.

## What it is

`rood.crafting` is an optional plugin, listed on Options > Plugins and off by default. It replaces the Workshop's Combine flow with a screen organised around results instead of pairs. It works in both the classic and the modern menus. It replaces the developer example `rood.craftbook`, which gets deleted once this lands.

Three screens, in the look of whichever menu is in use (see the 2026-12-12 mockups in the session's widget `crafting_plugin_mockups`):

1. **Make.** Lists every weapon, shield and armour piece reachable from the bag and storage at this workshop's materials. Each row shows the number of steps, plus "(Storage, 1x)" when a step needs an item from storage. The row in focus shows its route, one line per combine (`A + B → C`). Beside it is the result compared with what is equipped now: stats, class, affinity and type values, shown as +/− changes. Rows can be sorted by steps, by the stat gained, or by type.
2. **Any weapon.** Pick any weapon (or shield or armour) the game can make. The screen shows every route to it, how far along each route the player already is ("2 of 3 ready"), and the items still missing, greyed out. Where a missing item can itself be made from what the player has, that is shown too. The steps that are ready can be crafted from here.
3. **Confirm.** Lists **Requires**: every item the route uses up, with tags for equipped items (their gems go back to the bag) and **(Storage)** items. Then **Result**. One press of ✕ runs the whole route. Nothing changes before that press.

Classic Combine stays one press away from the Make screen, so the original screen can always be reached.

### Wording

The owner wants it terse: "Requires", "Result", "(Storage)", "(Storage, 1x)". Every label gets trimmed the same way.

## Goals

- From any workshop: see everything you can make from bag and storage, with routes several combines deep.
- Craft a whole route with one confirm, with every item it uses up shown first.
- A reference view of any weapon, with partial routes.
- The same behaviour in the classic and modern menus. The classic look uses the game's own windows, font and bars, with only the typography upgraded. The modern look follows the modern menus' theme.

## Non-goals

- Changing what any combine produces. The game's own rules decide every result.
- Setup (assemble and disassemble), gems, rename and repair. These are later candidates, not part of this design.
- Accessories. The game does not combine them.

## Anti-goals (a failure even if it works)

- An item lost, duplicated or changed in any way the game's own Combine would not produce. Each step must equal the original doing that single combine: the same records, slots and defragmenting.
- A save that differs from what the original would write after the same combines.
- Recipes copied from a guide, or tables typed in by hand. Everything comes from the game's own data and code.
- Gameplay changes with the plugin off. With it off, the Workshop is the original's.

## Constraints

- Gameplay quality-of-life lives in optional plugins. The plugin is Lua and data, hot-reloaded. The core adds only the general hooks and game calls it needs.
- Look and feel parameters live in data (the plugin's `M.look`, the modern theme). Nothing is hard-coded.
- No PS1 patches or bridges.
- No game data or game text in the repository. Names come from the game at run time.
- Real-play captures in the owner's settings before landing, at 4:3 and 16:9.

## Approaches considered

- **A. A Lua plugin with new Workshop hooks (chosen by the owner).** Both Combine screens, MENUC's and the modern Workshop tab, get a hook that lets a plugin take the screen over. The plugin draws its screens with `rood.draw` in both looks. A new core call runs the game's own combine on real items, one step at a time, fetching from storage first. The planner walks the game's combine tables, read at run time. This is the most work up front. In exchange it is editable, hot-reloaded and testable headless, other modders can build on the same hooks, and it fits the plugin direction.
- B. Drive the original Combine screen with synthetic presses, the way the native Data screen's planner does. Item safety comes for free, but it is slow to watch, breaks when a screen changes, and exists only in the classic look. That breaks the both-menus rule. Rejected.
- C. A native C screen in the core that the plugin only switches on. Quicker, but the gameplay logic would live in core C, against the optional-plugin rule. Rejected.

## How (decided)

- **Hook.** A new registry kind (say `menu.workshop_screen`) is honoured by MENUC's Combine entry and by the modern Workshop tab. While a plugin holds it, the plugin's screen replaces Combine. Input, drawing and back-out go through it. Classic Combine is a plugin action that hands the screen back to the original. The model to follow is the menu extension pattern in `pc/src/ui/menu_ext.h`: data rows, plus queries and actions through a provider.
- **Doing a combine.** This is a named core effect (`menu_effects.h`, `rood.game.effect`). The plugin asks, and the core checks and executes with the game's own combine logic (MENUC 168.c). One effect call performs one combine step. The plugin runs a route as a sequence of steps. A failed check stops the route, leaving the steps already done as the original would have left them.
- **Storage.** A route that needs a storage item moves it to the bag first, through the core's storage path (the same one `rood.storage` uses, `pc_effect_*`). Reading storage contents at a workshop needs a core query. Today the container's records live in MENUD's memory only while the Container screen runs (Extensions.md, "Player state").
- **Planner.** It runs in Lua over plain data. The core exposes the game's combine rules as tables read from the game at run time: type by type, material by material, plus the workshop's materials. `rood.game.combine(a, b)` checks the planner's predictions. Routes are capped at a few steps (a tunable in `M.look` or the plugin's settings) so that the reachable set stays small.
- **Equipped items and assembled weapons.** The game only combines blades, shields and armour records. A blade that sits in an assembled weapon gets that weapon taken apart, and its grip and gems go to the bag. Anything equipped that a combine uses gets unequipped, and the result lands in the bag loose (MENUC 168.c). The planner prefers loose, unequipped items. It uses an assembled or equipped one only when the route needs it, and Confirm tags it. What happens after the route is the player's pick, made on Confirm (owner, 12-12: "prompt the user"). When a route takes apart an assembled or equipped weapon, Confirm shows one extra line, **After: Reassemble · Leave loose**, switched with ←/→. *Reassemble* rebuilds the new blade with the old weapon's grip and gems, and re-equips it if the old one was equipped; Result then reads "[weapon], equipped". Each step is the game's own Assemble and Equip, run after the route's combines. *Leave loose* stops where the game stops, with the blade in the bag. The line is absent when the route touches nothing assembled or equipped. (Call made in review: Reassemble is the first pick, and the plugin remembers the last pick. If the grip no longer fits the new blade's type, or the gems no longer fit, Reassemble is greyed out with the reason, and the pieces go to the bag.)
- **Prediction (call made in review).** Results depend on the actual records (DP and PP averaged, classes and affinities merged), so a multi-step route combines intermediates that don't exist yet. The core adds a combine that runs the game's own code on caller-supplied copies, so every step of a route is predicted exactly, stats included. The Make screen's stat changes and sorting cover multi-step rows too.
- **Rows and copies (call made in review).** A Make row is one result: kind, type and material. Its route is the best found by this rule: fewest steps, then fewest storage items, then the lowest-value items used up. Other routes to the same result appear when the row is expanded. "Any weapon" uses the same planner, but with type-level items standing in for ones the player doesn't own. Those show greyed out as missing.
- **Comparison (call made in review).** A blade result is compared with the equipped weapon as it would be with that blade in place of its own (same grip and gems). Shields are compared with the equipped shield. Armour is compared with the equipped piece in the result's body slot.
- **Storage (call made in review).** The core reads the container from the game's save-side data at the workshop, with no need to open the Container screen. It does not depend on `rood.storage` being enabled. Before step 1, a route is checked whole: bag room for every withdrawal, every material allowed, every item still present. A route that fails the check doesn't start, so nothing stops halfway for a reason known in advance.
- **Screen takeover (call made in review).** The new core machinery is in scope for this plan: input routing, drawing and back-out in MENUC's Combine and in the modern Workshop tab, plus any `rood.draw` classic primitives that are missing (the game's windows, bars and font are already there). "Classic Combine" hands the screen back to MENUC's own state.

## Left to the builder

- The exact hook and effect names, and how the modern Workshop tab hands its screen to a plugin.
- The data shape of the combine tables and where in the game they are read.
- How storage is read at a workshop.
- The route cap's default, and the sort orders.
- Test design. At minimum:
  - each single step against the original's Combine on the same items (memory hash);
  - a multi-step route against the same steps done by hand in the original;
  - plugin off: the Workshop is the original's;
  - both looks drawn, at 4:3 and 16:9.
