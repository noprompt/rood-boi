//! HP healed: the amount a healing action restores (pc/src/game/BATTLE/BATTLE.PRG/146C.c).
const std = @import("std");
const psx = @import("common").psx;
const v = @import("views_146C");
const c = @import("c_146C");

/// A table's entry for the hit's affinity (sourceAffinity: the hit's affinity less 1). A hit without one (affinity 0, so
/// sourceAffinity 0xFF) has no entry: 0. (The original read past the table's end, into whatever the build laid after it.)
fn affinityTerm(table: anytype, affinity: u8) c_int {
    return if (affinity < table.len) @as(c_int, table[affinity]) else 0;
}

/// orig: _hpHealed (pc/src/game/BATTLE/BATTLE.PRG/146C.c)
/// The HP that hit `nHit` of `action` restores from `source` to `target` (a stat calculator): the source's
/// intelligence with its weapon (if drawn) and accessory against the target's intelligence, armour and shield
/// (if drawn) by the hit's type and affinity (none: no affinity terms), through vs_battle_applyDamageGemMultiplier, never below 0; with `withRandMod` a smoothed
/// spread of -5..5 and, on the first hit, the target's affinity reaction (vs_items_growDefenderEquipmentRatings).
pub fn hpHealed(action: ?*v.vs_action_t, source: ?*v._hitEntity_t, target: ?*v._hitEntity_t, nHit: c_int, withRandMod: c_int) callconv(.c) c_short {
    const act = action.?;
    const tgt = target.?;
    const actors = v.g.vs_battle_actors();
    // The C's sp18 is an uninitialised local; only weaponAffinity is read before it is set (below).
    var sp18 = std.mem.zeroes(v._hitIntermediate);

    // the actor indices are not bounded by the C
    const sourceActor = psx.get(psx.at(actors, source.?.target.targetActor).*.?.stats).?;
    const targetActor = psx.get(psx.at(actors, tgt.target.targetActor).*.?.stats).?;
    const limb: c_int = tgt.target.targetLimb;
    const limbp = psx.at(&targetActor.limbs, limb);
    const hit = psx.at(&act.hitParams, nHit);

    sp18.sourceClass = psx.conv(u8, psx.getBits(sourceActor, "enemyClass"));
    sp18.@"type" = psx.conv(u8, psx.getBits(hit, "type"));
    sp18.sourceAffinity = psx.conv(u8, @as(c_int, psx.getBits(hit, "affinity")) -% 1);
    sp18.value = psx.conv(i16, sourceActor.intelligence);
    // affinity 0 (none) makes sourceAffinity 0xFF: no affinity table has an entry for it (affinityTerm: 0). The
    // affinity reaction below still runs for it (kind 255: vs_items_growDefenderEquipmentRatings' defined path)
    const affinity = sp18.sourceAffinity;

    if (psx.at(actors, sourceActor.actorId).*.?.weaponDrawn & 1 != 0) {
        sp18.value = psx.conv(i16, @as(c_int, sp18.value) +% sourceActor.weapon.currentInt);
        if (affinity != 0) {
            sp18.weaponAffinity = psx.conv(i16, affinityTerm(&sourceActor.weapon.classAffinityCurrent.affinity[0], affinity));
        }
        // Original bug: with sourceAffinity 0 (the hit's affinity 1) weaponAffinity is read uninitialised (the
        // object keeps a caller's register): 0 here (PORTING.md §11.4).
        sp18.weaponDamage = sp18.weaponAffinity;
        if (sourceActor.weapon.maxDp != 0) {
            sp18.weaponDamage = psx.conv(i16, @as(c_int, sp18.weaponAffinity) -% @divTrunc((@as(c_int, sourceActor.weapon.maxDp) -% sourceActor.weapon.currentDp) *% 100, @as(c_int, sourceActor.weapon.maxDp)));
        }
        if (sourceActor.weapon.maxPp != 0) {
            sp18.weaponDamage = psx.conv(i16, @as(c_int, sp18.weaponDamage) +% @divTrunc(@as(c_int, sourceActor.weapon.currentPp) *% 100, @as(c_int, sourceActor.weapon.maxPp)));
        }
    } else {
        sp18.weaponClass = 0;
        sp18.weaponAffinity = 0;
        sp18.typeValue = 0;
        sp18.weaponDamage = 0;
    }

    sp18.value = psx.conv(i16, @as(c_int, sp18.value) +% sourceActor.accessory.currentInt);
    sp18.weaponDamage = psx.conv(i16, @as(c_int, sp18.weaponDamage) +%
        (@as(c_int, psx.at(&sourceActor.accessory.types, sp18.@"type").*) +% affinityTerm(&sourceActor.accessory.affinities, affinity)));
    sp18.weaponDamage = psx.conv(i16, @divTrunc(@as(c_int, sp18.weaponDamage), 4) +% 100);
    sp18.mediatingStat = psx.conv(i16, targetActor.intelligence);
    sp18.armorStat = limbp.armor.currentInt;
    sp18.shieldStat = 0;
    sp18.armorStatFactor = 100;
    sp18.shieldStatFactor = 100;
    sp18.statFactor = 100;

    if (sp18.@"type" != 0) {
        sp18.statFactor = psx.conv(i16, @as(c_int, psx.at(&limbp.types, sp18.@"type").*) +% 100);
        sp18.armorStatFactor = psx.conv(i16, @as(c_int, psx.at(&limbp.armor.types, sp18.@"type").*) +% 100);
    }
    if (affinity != 0) {
        sp18.statFactor = psx.conv(i16, @as(c_int, sp18.statFactor) +% affinityTerm(&limbp.affinities, affinity));
        sp18.armorStatFactor = psx.conv(i16, @as(c_int, sp18.armorStatFactor) +% affinityTerm(&limbp.armor.classAffinityCurrent.affinity[0], affinity));
    }
    if (limbp.armor.maxDp != 0) {
        sp18.armorStatFactor = psx.conv(i16, @as(c_int, sp18.armorStatFactor) -% @divTrunc(@divTrunc((@as(c_int, limbp.armor.maxDp) -% limbp.armor.currentDp) *% 100, @as(c_int, limbp.armor.maxDp)), 4));
    }

    if (psx.at(actors, targetActor.actorId).*.?.weaponDrawn & 1 != 0) {
        sp18.shieldStat = targetActor.shield.currentInt;
        if (sp18.@"type" != 0) {
            sp18.shieldStatFactor = psx.conv(i16, @as(c_int, sp18.shieldStatFactor) +% psx.at(&targetActor.shield.types, sp18.@"type").*);
        }
        if (affinity != 0) {
            sp18.shieldStatFactor = psx.conv(i16, @as(c_int, sp18.shieldStatFactor) +% affinityTerm(&targetActor.shield.classAffinityCurrent.affinity[0], affinity));
        }
        if (targetActor.shield.maxDp != 0) {
            sp18.shieldStatFactor = psx.conv(i16, @as(c_int, sp18.shieldStatFactor) -% @divTrunc(@divTrunc((@as(c_int, targetActor.shield.maxDp) -% targetActor.shield.currentDp) *% 100, @as(c_int, targetActor.shield.maxDp)), 4));
        }
        if (targetActor.shield.maxPp != 0) {
            sp18.shieldStatFactor = psx.conv(i16, @as(c_int, sp18.shieldStatFactor) +% @divTrunc(@divTrunc(@as(c_int, targetActor.shield.currentPp) *% 100, @as(c_int, targetActor.shield.maxPp)), 4));
        }
    }

    sp18.mediatingStat = psx.conv(i16, @as(c_int, sp18.mediatingStat) +% targetActor.accessory.currentInt);
    sp18.statFactor = psx.conv(i16, @as(c_int, sp18.statFactor) +%
        (@as(c_int, psx.at(&targetActor.accessory.types, sp18.@"type").*) +% affinityTerm(&targetActor.accessory.affinities, affinity)));
    var attack = @divTrunc(@as(c_int, sp18.value) *% sp18.weaponDamage, 100);
    attack = @divTrunc(attack *% (@as(c_int, psx.getBits(hit, "statFactor")) *% 10 +% 100), 100);
    var defense = (@as(c_int, sp18.mediatingStat) -% 20) *% sp18.statFactor;
    defense +%= @as(c_int, sp18.shieldStat) *% sp18.shieldStatFactor;
    defense +%= @as(c_int, sp18.armorStat) *% sp18.armorStatFactor;
    defense = @divTrunc(defense, @divTrunc(@as(c_int, targetActor.risk), 2) +% 100);
    // the short parameter truncates attack - defense
    var value: c_short = c.vs_battle_applyDamageGemMultiplier(@ptrCast(act), psx.conv(c_short, attack -% defense), @ptrCast(sourceActor), @ptrCast(targetActor));
    if (value < 0) {
        value = 0;
    }
    const spread: c_int = if (withRandMod != 0) c.vs_main_getRandSmoothed(11) -% 5 else 0;
    value = psx.conv(c_short, @as(c_int, value) +% spread);
    if (value < 0) {
        value = 0;
    }
    if (withRandMod != 0 and nHit == 0) {
        if (affinity != 0) {
            if (tgt.kind == 0) {
                c.vs_items_growDefenderEquipmentRatings(@ptrCast(act), @ptrCast(targetActor), 0, @as(c_int, affinity) +% 1, limb);
            }
        }
    }
    return value;
}
