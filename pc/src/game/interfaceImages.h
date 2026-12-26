#pragma once
/* The interface's images (SYSTEM.DAT and its fonts: INITBTL 18.c _loadSystemDat, vs_menu_frameworkInitGameInterface; pc/src/images.h) as the
 * menus and the HUD name them in their draws: by image, with the image's own texels and CLUT places. */
#include "gpu.h"

/* interface.icons' page word (the menus' icons, digits, words, buttons and frames) with the blend mode. */
static inline u_short vs_iconsPage(int blend) { return pc_image_page_word(pc_image_named("interface.icons"), blend); }
/* interface.battle_sheet's (the battle words, the status words, the compass) with the blend mode. */
static inline u_short vs_battleSheetPage(int blend) { return pc_image_page_word(pc_image_named("interface.battle_sheet"), blend); }
/* The palette word of a CLUT in a font's last rows (they hold the interface's CLUTs): font 0-2, the CLUT's first colour x (a CLUT every 16),
 * `up` rows above the font's last row. */
static inline u_short vs_fontClut(int font, int x, int up)
{
    static char const* const names[] = { "interface.font0", "interface.font1", "interface.font2" };
    static short const last[] = { 223, 223, 157 }; /* (the fonts are 224, 224 and 158 rows) */
    return pc_image_palette_word(pc_image_named(names[font]), x, last[font] - up);
}
/* The palette word of the CLUT `x` colours along the CLUT rows that run on from font1 into font2 (x 0..127: font1's 64 colours, then
 * font2's; `up` rows above their last), as the menus' row labels count their colours (58EC.c: 16 a colour). Colours past the two
 * fonts wrap round them (the game has eight; the space's own wrap reached other images, which are not CLUT rows). */
static inline u_short vs_fontRowClut(int x, int up)
{
    x &= 127;
    return x < 64 ? vs_fontClut(1, x, up) : vs_fontClut(2, x - 64, up);
}
