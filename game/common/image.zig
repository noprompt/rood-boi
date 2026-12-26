//! Uploads into the texture space, each named where the game makes it (the image table, T5: pc/src/image_table.h,
//! pc/docs/plans/2026-12-22-t5-texture-space.md). `name` is "subsystem.what".

/// What the upload is (pc/src/upload_mode.h pc_image_kind).
pub const texture: c_int = 1;
pub const palette: c_int = 2;
pub const picture: c_int = 3;

extern fn pc_surface_upload(rect: *const anyopaque, pixels: ?*const anyopaque, role: c_int, kind: c_int, name: [*c]const u8) void;

/// The upload of `pixels` into the rectangle `rect` (a RECT), as a `kind` named `name`.
pub fn upload(rect: *const anyopaque, pixels: ?*const anyopaque, kind: c_int, name: [*c]const u8) void {
    pc_surface_upload(rect, pixels, 0, kind, name);
}

/// Images by name (pc/src/images.h): an image asked for by its public name and size gives a handle (0: none); its words are written by
/// handle at places in the image; a draw names it by the page and palette words its handle gives (until draws carry handles).
pub const Image = c_int;
pub extern fn pc_image_create(name: [*c]const u8, w: c_int, h: c_int) Image;
pub extern fn pc_image_named(name: [*c]const u8) Image;
pub extern fn pc_image_write(image: Image, x: c_int, y: c_int, w: c_int, h: c_int, words: ?*const anyopaque) void;
pub extern fn pc_image_page_word(image: Image, blend: c_int) c_ushort;
pub extern fn pc_image_palette_word(image: Image, x: c_int, y: c_int) c_ushort;

/// The whole of a new `w` x `h` image named `name`, written from `words`.
pub fn create(name: [*c]const u8, w: c_int, h: c_int, words: ?*const anyopaque) void {
    pc_image_write(pc_image_create(name, w, h), 0, 0, w, h, words);
}
