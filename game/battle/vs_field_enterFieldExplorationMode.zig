//! Clears the camera mode and marks the room as seen (pc/src/game/BATTLE/BATTLE.PRG/146C.c).
const v = @import("views_146C");
const c = @import("c_146C");

/// orig: vs_field_enterFieldExplorationMode (pc/src/game/BATTLE/BATTLE.PRG/146C.c)
/// Sets vs_battle_execMode to 1, clears the camera mode and marks the room seen.
/// orig: vs_field_returnToFieldExploration (pc/src/game/BATTLE/BATTLE.PRG/146C.c)
/// vs_field_returnToFieldExploration is the same code: the original's wrapper of it (the same body once inlined).
/// ROOD_PC: an event's picture (a GIM image set) still held when the field begins is given up here: no event is left to release it. The
/// scripts hand a picture from an event to the next (a chain, or a room change whose next room's entry event releases it), and the field
/// never begins between the two; a scene played out of story order (a warp: 19/0, whose picture 9/12's event releases only while the
/// story has not passed it) left it, its pages held and its images over the pages the next effect takes.
pub fn vs_field_enterFieldExplorationMode() callconv(.c) void {
    v.g.vs_battle_execMode().* = 1;
    v.g._cameraMode().* = 0;
    c.vs_render_releaseGimImageSet();
    c._setRoomSeen();
}
