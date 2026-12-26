//! Turns an actor toward a target point and starts its pose animation
//! (pc/src/game/BATTLE/BATTLE.PRG/30DB0.c).
const fixed_angle = @import("common").fixed_angle;
const common = @import("common");
const psx = common.psx;
const v = @import("views_30DB0");
const c = @import("c_30DB0");

/// orig: vs_battle_playSpellCastAnimation (pc/src/game/BATTLE/BATTLE.PRG/30DB0.c)
/// Faces actor `slot` toward `target` (phase 0 only) and starts its pose animation for `phase`.
pub fn vs_battle_playSpellCastAnimation(slot: c_int, target: ?*v.SVECTOR, phase: c_int) callconv(.c) void {
    const sp10 = [2]u8{ 0x55, 0x58 };
    const sp18 = [2]u8{ 0x57, 0x59 };
    var sp20: [*c]c.u_short = null;

    const actor = psx.at(v.g.vs_actors_actorRecords(), slot).* orelse return;

    if (phase == 0) {
        var diff: c_int = undefined;
        if (target) |vec| {
            const dx: c_int = @as(c_int, vec.vx) -% @as(c_int, actor.instance.position.vx);
            const dz: c_int = @as(c_int, vec.vz) -% @as(c_int, actor.instance.position.vz);

            var angle: c_int = if (dx == 0 and dz == 0)
                @as(c_int, actor.instance.facing)
            else
                (0xC00 -% fixed_angle.atan2Angle(dz, dx)) & 0xFFF;

            angle -%= @as(c_int, actor.instance.facing);

            if (angle > 4096 / 2) {
                angle -%= 4096;
            } else if (angle < -4096 / 2) {
                angle +%= 4096;
            }

            diff = angle;
        } else {
            diff = 0;
        }

        actor.instance.facingDelta = psx.conv(i16, diff);
        actor.instance.turnFrames = 10;

        if (@as(c_int, actor.collisionRadius) > 0x80) {
            actor.instance.turnFrames = 20;
        }
    }

    // phase is 0 (start_cast) or 1 (the action's start); any other value counts as 1 (the original read past sp10's end).
    const pose: usize = if (phase == 0) 0 else 1;
    var anim: c_int = @as(c_int, sp10[pose]);
    if (psx.getBits(&actor.instance, "weaponDrawn") != 0) {
        anim +%= 100;
    }

    _ = c.vs_actors_findActorAnimationHeader(@ptrCast(actor), anim, &sp20);

    if (sp20 == null) {
        anim = @as(c_int, sp18[pose]);
        if (psx.getBits(&actor.instance, "weaponDrawn") != 0) {
            anim +%= 100;
        }
    }

    _ = c.vs_actors_playActorAnimation(slot, anim, 0, 6);
    c.vs_actors_headTrackingSpeed(@ptrCast(actor));
}
