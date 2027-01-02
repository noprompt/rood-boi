/* The images' places in time (present_pace.h). */
#include <math.h>
#include <string.h>
#include "present_pace.h"

static const double WHOLE = 0.02;        /* a cap this near a whole number of refreshes is one (239.76 Hz over 59.94 * 2) */
static const double READY_UP = 4, READY_DOWN = 64; /* pc_pace ready: the part of the way it goes */
static const double USUAL = 32, USUAL_MOST = 1e6; /* pc_pace usual: the same; a field's counts at most so much later than it (ns) */
static const double READY_OVER = 8e5; /* at most so much over the usual (ns): later than that, a picture misses its refresh rather than all of them the player's hand */
static const double PLACE = 8;                /* pc_pace place: averaged over so many */
static const double OVER_STEP = 1e5, OVER_MISSED = 0.14; /* pc_pace over: goes by such steps (ns) to where this share of the pictures is later: what
 * a display may cost that has a refresh just there, one field in seven showing its picture a refresh late. Fewer (one in ten), and the aim is out at the ends of pictures that are ready
 * now a little earlier and now later: all of them wait a whole refresh for the last few. */
static const int JUDGED = 48;            /* images per verdict on the machine */
static const int LATE_MOST = 8;          /* late ones among them that are not chance */
static const double STEPS = 128, LONGEST = 1.5; /* the kept refresh: averaged over so many pictures, at most so many of the reported one */
static const double PULL = 8;              /* the grid goes this part of the way to where a picture was seen */
static const double ROOM_FIRST = 1.5e6, ROOM_LEAST = 5e5, ROOM_STEP = 1e5; /* pc_pace room (ns): wider after a picture that missed its refresh, narrower slowly */
static const double CALL_UP = 64, CALL_DOWN = 4; /* pc_pace call: the part of the way it goes: a call that is held up now and then is not the usual one */
static const double FREE = 1.0 / 32;        /* refreshes left free, a field */
static const double SOON = 0.25;           /* seen within this part of a refresh is at once */
static const double FOLLOWS = 0.9, LEADS = 0.6; /* pc_pace soon over the first: the display follows; under the second: no more */
static const int TOLD = 48;                 /* pictures seen before a display is known not to follow */
static const int BEHIND_FOR = 12, BEHIND_MOST = 2;
static const double NO_WAIT = 0.25;         /* a wait for less of a refresh is the call's own time, on a busy machine */
static const double BUSY = 2.0 / 3;        /* the most of the time that goes into drawing images: the rest is the game's own records' */
static const double BUSY_CARD = 0.8;       /* the same for the graphics card */
static const double TRY_FIRST = 5e9, TRY_MOST = 80e9; /* the faster rate is tried again after so long (ns), twice as long after each failure */

pc_pace_plan pc_pace_plan_for(double refresh_ns, double field_ns, int cap)
{
    double refreshes = field_ns / refresh_ns; /* a field */
    if (refreshes < 1 + WHOLE)
        return (pc_pace_plan) { 0, 1 };
    if (cap <= 0 || cap >= refreshes * (1 - WHOLE))
        return (pc_pace_plan) { 1, 0 };
    double step = refreshes / cap, whole = floor(step + 0.5);
    if (fabs(step - whole) < WHOLE * whole)
        return (pc_pace_plan) { (int)whole, 0 };
    return (pc_pace_plan) { 0, cap };
}

/* How much later than half-way between two refreshes a picture can be presented and still be seen at the next. */
static double spare(const pc_pace* p) { return p->tells && !p->follows ? fmax(p->refresh_ns / 2 - p->room, 0) : 0; }
static pc_pace_plan plan_now(const pc_pace* p)
{
    pc_pace_plan plan = pc_pace_plan_for(p->refresh_ns, p->field_ns, p->cap);
    if (p->follows && plan.every > 1) /* (no refreshes to count: even places in the field) */
        plan = (pc_pace_plan) { 0, p->cap };
    if (!p->slower)
        return plan;
    if (plan.every) { /* fewer images, still evenly spaced, while that leaves one a field */
        int steps = p->slower;
        const double most = p->field_ns / (plan.every * p->refresh_ns), least = p->field_ns / ((plan.every + 1) * p->refresh_ns);
        if (p->tells && p->apart && !p->follows && fabs(most - floor(most + 0.5)) < WHOLE * most) {
            /* (From every refresh to every second is half of them at once. Where a field is a whole number of refreshes, the whole numbers between the two come
             * first, the same refreshes every field: 3 of 4, each image the game's time at its own.) */
            for (int n = (int)floor(most + 0.5) - 1; n > least * (1 + WHOLE); --n)
                if (!--steps)
                    return (pc_pace_plan) { 0, n };
        }
        plan.every += steps;
        const double images = p->field_ns / (plan.every * p->refresh_ns);
        if (!p->tells && images >= 1) /* (nothing to count refreshes by: as many every field) */
            return (pc_pace_plan) { 0, (int)floor(images + WHOLE) };
        if (plan.every * p->refresh_ns <= p->field_ns * (1 + WHOLE))
            return plan;
        return (pc_pace_plan) { 0, 1 };
    }
    plan.images = plan.images - p->slower < 1 ? 1 : plan.images - p->slower;
    return plan;
}
static double images_now(const pc_pace* p) /* a field */
{
    pc_pace_plan plan = plan_now(p);
    return plan.every ? p->field_ns / (plan.every * p->refresh_ns) : plan.images;
}
/* Drawing at this rate takes more than the renderer or the graphics card has. */
static int busy(const pc_pace* p)
{
    double images = images_now(p);
    return p->cost > 2 * p->refresh_ns || p->cost * images > BUSY * p->field_ns || p->card * images > BUSY_CARD * p->field_ns || (!p->apart && images > 1 + WHOLE && p->card + p->cost > BUSY_CARD * p->field_ns / images) /* (one queue: an image is drawn between two presents) */;
}
static int slowest(const pc_pace* p) { pc_pace_plan plan = plan_now(p); return !plan.every && plan.images == 1; }

static void count_images(pc_pace* p)
{
    const pc_pace_plan plan = plan_now(p);
    if (!plan.images)
        p->owed += p->field_ns / (plan.every * p->refresh_ns) - (plan.every == 1 ? FREE : 0);
    p->count = plan.images ? plan.images : (int)floor(p->owed + WHOLE);
    p->count = p->count < 1 ? 1 : p->count;
    p->owed = plan.images ? 0 : fmin(p->owed - p->count, 1);
}
static double grid_from(const pc_pace* p, double t) { return p->grid + ceil((t - p->grid) / p->refresh_ns) * p->refresh_ns; }
/* Every field aims by its own place (a cap's steps, and those of a machine that does not keep up, are the same in every field). */
static int by_place(const pc_pace* p) { return p->tells && !p->follows && p->apart && plan_now(p).every == 1; }
static double place_lag(const pc_pace* p, unsigned field)
{
    const double lag = p->place[field % PC_PACE_PLACES] + fmin(p->over, READY_OVER) + p->copy - spare(p);
    return lag > 1.5 * p->field_ns ? 1.5 * p->field_ns : lag;
}
void pc_pace_field(pc_pace* p, long long start, long long done, long long now, double refresh_hz, long long field_ns, int cap, int follow)
{
    double said_ns = refresh_hz > 1 ? 1e9 / refresh_hz : (double)field_ns;
    if (said_ns != p->said_ns || cap != p->cap || (double)field_ns != p->field_ns) {
        pc_pace_none(p);
        const int showing = p->showing, apart = p->apart, tells = p->tells;
        const unsigned left = p->left;
        memset(p, 0, sizeof *p);
        p->showing = showing, p->apart = apart, p->tells = tells, p->left = left, p->room = ROOM_FIRST;
        p->said_ns = p->refresh_ns = said_ns, p->field_ns = (double)field_ns, p->cap = cap;
        p->grid = (double)now, p->try_after = TRY_FIRST, p->slot = -1;
    }
    double want = 0, first = 0, last = 0;
    ++p->fields;
    if (follow && p->field_ns / p->refresh_ns >= 1 + WHOLE) {
        /* (a picture reaches the window when the card is done with it) */
        if (!p->usual) {
            p->ready = p->usual = (double)(done - start) + p->card, p->over = READY_OVER;
            for (int i = 0; i < PC_PACE_PLACES; i++)
                p->place[i] = p->usual;
        }
        /* (presented later than its time by this much, it is still seen at its refresh) */
        want = fmin(p->ready, p->usual + READY_OVER) + p->copy - spare(p);
        want = want > 1.5 * p->field_ns ? 1.5 * p->field_ns : want;
        first = last = place_lag(p, 0);
        for (unsigned i = 1; i < PC_PACE_PLACES; i++)
            first = fmin(first, place_lag(p, i)), last = fmax(last, place_lag(p, i));
    } else
        p->lag = 0, p->next_lag = 0;
    p->lag += (want - p->lag) / 8;
    p->images = 0, p->moved = 0;
    if (want && by_place(p)) {
        p->start = (double)start + (p->next_lag ? p->next_lag : place_lag(p, p->fields));
        p->next_lag = place_lag(p, p->fields + 1); /* (decided now: this field's images go up to where that one begins) */
        p->until = (double)start + p->field_ns + p->next_lag;
        /* (A refresh that only some fields are ready for: the game's field begins at it for all of them.) */
        const double at = grid_from(p, (double)start + first);
        p->since = at < (double)start + last ? at : (double)start + first;
    } else
        p->start = p->since = (double)start + p->lag, p->until = p->start + p->field_ns, p->next_lag = 0;
    if (!p->apart && p->slower && slowest(p)) /* (the last picture goes to the card before the image drawn now, which would hold it up) */
        for (int i = 0; i < p->queued; i++)
            p->queue[(p->head + i) % PC_PACE_QUEUE].at = p->queue[(p->head + i) % PC_PACE_QUEUE].at < now ? p->queue[(p->head + i) % PC_PACE_QUEUE].at : now;
    if (p->slower && busy(p) && !slowest(p)) /* (the kept refresh moved, and with it what this many steps leave) */
        ++p->slower, ++p->slowed, p->try_at = (double)now + p->try_after;
    if (p->slower && (double)now >= p->try_at) {
        --p->slower;
        if (busy(p)) { /* (no need to try) */
            ++p->slower, p->try_at = (double)now + p->try_after;
            count_images(p);
            return;
        }
        p->window = p->late = p->others = p->in_time = 0, p->trying = 1;
        p->try_at = (double)now + p->try_after; /* (failed before then: twice as long, judge) */
    }
    count_images(p);
}

/* A cost averaged over its last 16 images. One that took far longer (a pipeline made, a file read) says little about the next: it counts as twice the average at most, which
 * a machine that did become slower is at in a few images. */
static void cost_of(double* average, double took)
{
    const double most = 2 * *average + 5e5;
    *average += ((took < most ? took : most) - *average) / 16;
}
void pc_pace_drawn(pc_pace* p, int first, long long at, long long begun, long long took_ns, long long now_ns)
{
    const double now = (double)now_ns, past = (double)at + p->refresh_ns / 2;
    cost_of(&p->cost, (double)took_ns);
    /* Begun too late already: held up by what came before it, which was counted. And a field's first is drawn however few images the field has (a new game frame's takes the
     * longest: all it records is new): that it was late says nothing about how many there is time for. What it costs is in the average. */
    const int in_time = !first && (double)begun <= past;
    p->others += !first, p->in_time += in_time, p->late += in_time && now > past;
    if (++p->window < JUDGED && p->late < LATE_MOST)
        return;
    if (p->others && !p->in_time) /* (and what holds them up does not end) */
        p->late = LATE_MOST;
    if ((p->late >= LATE_MOST || busy(p)) && !slowest(p)) {
        if (p->trying)
            p->try_after = now < p->try_at ? p->try_after * 2 : TRY_FIRST;
        p->try_after = p->try_after > TRY_MOST ? TRY_MOST : p->try_after;
        ++p->slower, p->trying = 0;
        ++p->slowed, p->slowed_late += p->late >= LATE_MOST;
        p->try_at = now + p->try_after;
    }
    p->window = p->late = p->others = p->in_time = 0;
}
int pc_pace_slot(const pc_pace* p)
{
    unsigned used = (p->slot >= 0 ? 1u << p->slot : 0) | (p->showing ? 1u << (p->showing - 1) : 0);
    for (int i = 0; i < p->queued; i++)
        used |= 1u << p->queue[(p->head + i) % PC_PACE_QUEUE].slot;
    for (int s = 0; s < PC_PACE_SLOTS; s++)
        if (!(used >> s & 1))
            return s;
    return -1;
}
void pc_pace_push(pc_pace* p, struct pc_pace_show show)
{
    if (p->queued == PC_PACE_QUEUE)
        p->left |= 1u << p->queue[p->head].slot, p->head = (p->head + 1) % PC_PACE_QUEUE, --p->queued;
    p->queue[(p->head + p->queued++) % PC_PACE_QUEUE] = show;
}
void pc_pace_none(pc_pace* p)
{
    for (; p->queued; --p->queued, p->head = (p->head + 1) % PC_PACE_QUEUE)
        p->left |= 1u << p->queue[p->head].slot;
}
int pc_pace_next(pc_pace* p, long long now, struct pc_pace_show* show, long long* next)
{
    *next = 0;
    while (p->queued) {
        struct pc_pace_show* e = &p->queue[p->head];
        if (!e->first && e->at - (long long)(p->refresh_ns / 2) > now) {
            *next = e->at - (long long)(p->refresh_ns / 2);
            return 0;
        }
        struct pc_pace_show* after = &p->queue[(p->head + 1) % PC_PACE_QUEUE];
        /* (Where every refresh has its picture, one shown after its own makes the next wait for the display, and that one the one after it: all of them a refresh late from then
         * on. It is left out with none behind it, too. A field's first is shown, and the next one left out for it.) */
        const int late = p->tells && !p->follows && !e->first && plan_now(p).every == 1 && (double)now + p->room > (double)e->at + p->refresh_ns / 2;
        const int gone = late || (p->queued > 1 && (after->at <= now || (double)now > (double)e->at + p->refresh_ns / 2));
        if (!gone)
            *show = *e, p->showing = e->slot + 1;
        else
            after->first |= p->queued > 1 && e->first, after->from = p->queued > 1 ? e->from : after->from, ++p->left_out, p->left |= 1u << e->slot;
        p->head = (p->head + 1) % PC_PACE_QUEUE, --p->queued;
        if (!gone)
            return 1;
    }
    return 0;
}

int pc_pace_image(pc_pace* p, long long now_ns, long long* at, float* phase)
{
    pc_pace_plan plan = plan_now(p);
    double now = (double)now_ns, half = p->refresh_ns / 2, end = p->until;
    const int field_rate = p->field_ns / p->refresh_ns < 1 + WHOLE; /* the display's: one a field, as soon as the frame is ready, for the refresh it ends at */
    if (field_rate || (p->slower && slowest(p))) { /* (no time for more: one a field, always at the same place in it) */
        *at = (long long)(p->start + (field_rate ? 0 : spare(p))), *phase = field_rate ? 0.999f : 0;
        p->last = p->shown = p->start;
        return !p->images++;
    }
    if (!p->tells || (p->follows && plan.images)) { /* (a display that follows is ready when the picture is) */
        if (p->images >= p->count)
            return 0;
        *phase = (float)p->images / (float)p->count;
        p->last = p->shown = p->start + p->images++ * p->field_ns / p->count;
        *at = (long long)p->last;
        return 1;
    }
    for (;;) {
        double from = p->last + half > p->start ? p->last + half : p->start, due = grid_from(p, from);
        if (now > due + half)
            due = grid_from(p, now - half); /* its refresh is past: the next, and the steps go on from there */
        p->grid = due; /* (counted from the last refresh used: the kept refresh changes) */
        if (due >= end) {
            if (p->images)
                return 0;
            due = end - 1; /* (a field shows its frame, however late) */
        }
        const double parts = plan.every ? p->field_ns / (plan.every * p->refresh_ns) : 0;
        /* A cap's steps start with the field where they go into it: further on than the next refresh, the player's hand would wait for the rhythm. */
        if (!p->images && plan.every > 1 && parts > 0.9 && fabs(parts - floor(parts + 0.5)) < WHOLE * parts
            && p->shown + plan.every * p->refresh_ns > fmax(p->start, now - half) + 1.15 * p->refresh_ns)
            p->shown = due - plan.every * p->refresh_ns;
        double wanted = plan.every ? p->shown + plan.every * p->refresh_ns - half : p->start + p->images * p->field_ns / plan.images;
        p->last = due;
        if ((due < wanted || (plan.images && p->images >= plan.images)) && (p->images || due + p->refresh_ns < end))
            continue; /* a refresh the cap leaves out */
        p->shown = due, ++p->images;
        *at = (long long)due;
        double place = (due - p->since) / p->field_ns;
        *phase = (float)(place < 0 ? 0 : place > 0.999 ? 0.999 : place);
        return 1;
    }
}

static void move(pc_pace* p, double by)
{
    p->grid += by, p->last += by, p->shown += by, p->moved += by;
    for (int i = 0; i < p->queued; i++)
        p->queue[(p->head + i) % PC_PACE_QUEUE].at += (long long)by;
}
static void keep_refresh(pc_pace* p, double longer)
{
    const double most = p->said_ns * (LONGEST - 1);
    p->longer += (longer - p->longer) / STEPS;
    p->longer = p->longer > most ? most : p->longer < -most / 2 ? -most / 2 : p->longer;
    p->refresh_ns = p->said_ns + p->longer;
}
long long pc_pace_soonest(const pc_pace* p, const struct pc_pace_show* show)
{
    return show->at - (!show->first && p->tells && p->apart && p->told >= TOLD && !p->followed && !p->behind ? (long long)(p->refresh_ns / 4) : 0);
}
void pc_pace_ready(pc_pace* p, const struct pc_pace_show* show, long long rest_ns)
{
    if (show->first)
        cost_of(&p->copy, (double)rest_ns);
}
void pc_pace_shown(pc_pace* p, long long waited_ns)
{
    p->showing = 0;
    if (p->tells)
        return;
    /* (the window's queue was full: pictures wait in it, and the display is slower than it says, or was late) */
    const double early = (double)waited_ns < NO_WAIT * p->refresh_ns ? 0 : fmin((double)waited_ns, p->refresh_ns) + p->refresh_ns;
    if (early > 0)
        ++p->full, p->owed -= 2; /* (two refreshes without one empty it) */
    keep_refresh(p, 0.8 * (p->refresh_ns - p->said_ns + early));
}
void pc_pace_seen(pc_pace* p, long long at, long long presented, long long call_ns, long long seen_ns)
{
    const double seen = (double)seen_ns, aimed = (double)at + p->refresh_ns / 2;
    const double steps = floor((seen - aimed) / p->refresh_ns + 0.5); /* refreshes after the one it was for */
    const int taken = p->seen > aimed + (p->behind - 0.5) * p->refresh_ns; /* the picture before it was late, and was seen at this one's refresh */
    const double step = seen - p->seen, whole = floor(step / p->refresh_ns + 0.5);
    p->soon += ((seen - (double)presented < SOON * p->refresh_ns) - p->soon) / 16;
    p->follows = p->soon > (p->follows ? LEADS : FOLLOWS);
    p->followed |= p->follows, p->told += p->told < TOLD;
    if (p->follows) { /* (moving the grid to where it was seen would move that, too) */
        keep_refresh(p, 0);
        p->seen = seen, p->behind = p->behind_for = 0;
        return;
    }
    if (p->seen && whole >= 1 && whole <= 4)
        keep_refresh(p, step / whole - p->said_ns);
    p->seen = seen;
    const double before = aimed - (double)presented; /* presented so long before its refresh */
    const int held = (double)call_ns > 2 * p->call + 3e5; /* the call itself was held up: when the display got the picture is not known */
    const int in_time = before >= p->room && !held;
    p->call += ((double)call_ns - p->call) / ((double)call_ns > p->call ? CALL_UP : CALL_DOWN);
    /* In time, and still seen so many refreshes later each time: the way to the display takes them. */
    if (in_time && (int)steps != p->behind) {
        if (++p->behind_for >= BEHIND_FOR)
            p->behind = steps < 0 ? 0 : steps > BEHIND_MOST ? BEHIND_MOST : (int)steps, p->behind_for = 0;
    } else if (in_time && p->behind_for)
        --p->behind_for;
    if (before < p->refresh_ns / 2 - ROOM_STEP && in_time && !taken && (int)steps > p->behind) /* (later than usual, and the room was not enough) */
        p->room = fmin(p->room + ROOM_STEP, p->refresh_ns / 2);
    else if (!held)
        p->room -= (p->room - ROOM_LEAST) / 512;
    move(p, (seen - aimed - steps * p->refresh_ns) / PULL);
}
void pc_pace_card(pc_pace* p, long long took_ns, long long done_ns, unsigned field)
{
    cost_of(&p->card, (double)took_ns);
    if (done_ns < 0)
        return;
    /* (one very late field is not waited for in those after it) */
    const double late = (double)done_ns - p->ready;
    p->ready += late / (late > 0 ? READY_UP : READY_DOWN);
    p->usual += fmin((double)done_ns - p->usual, USUAL_MOST) / USUAL;
    double* place = &p->place[field % PC_PACE_PLACES];
    p->over += (double)done_ns > *place + p->over ? OVER_STEP * (1 - OVER_MISSED) : -OVER_STEP * OVER_MISSED;
    p->over = fmin(fmax(p->over, 0), READY_OVER);
    *place += fmin((double)done_ns - *place, USUAL_MOST) / PLACE;
}
