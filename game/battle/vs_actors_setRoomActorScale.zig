//! Copies the VECTOR argument to vs_actors_roomActorScale and sets every live actor's scale from its x (pc/src/game/BATTLE/BATTLE.PRG/30DB0.c).
const common = @import("common");
const psx = common.psx;
const v = @import("views_30DB0");

/// orig: vs_actors_setRoomActorScale (pc/src/game/BATTLE/BATTLE.PRG/30DB0.c)
/// Stores the vector into vs_actors_roomActorScale, then copies the vector's x (the low half of its word) into each non-null slot's
/// scale. (The original read it as a u_short past the end of vs_actors_modelRenderContext, the static before it.)
pub fn vs_actors_setRoomActorScale(arg0: ?*v.VECTOR) callconv(.c) void {
    v.g.vs_actors_roomActorScale().* = arg0.?.*;

    const table = v.g.vs_actors_actorRecords();
    var i: usize = 0;
    while (i < 17) : (i += 1) {
        if (table[i]) |slot| {
            slot.scale = psx.conv(i16, v.g.vs_actors_roomActorScale().vx);
        }
    }
}
