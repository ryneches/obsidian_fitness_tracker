# Russell's Obsidian Workout Tracker

This is a workout tracking system for [Obsidian](https://obsidian.md) built around a single hub note. I designed this with these ideas in mind :

- I don't want to think about anything while I'm at the gym. I just want to check off tasks.
- I don't want to spend a lot of planing. I just want to put the numbers into a table.
- When I make charts and stats, I want them to update automatically when I finish a workout.

So, it my tracker works like this : Press a button to create a workout note pre-filled from your current targets, check off exercises as you go, press a button to finish. A small script creates new workouts based on whatever is in the workout table and writes structured frontmatter into each workout note automatically so the history is queryable with Dataview and Charts.

It's automated enough to make routine days easy, but flexible enough not to make struggle days worse.

> [!IMPORTANT]
> **Stopped working after updating Obsidian?** Version 1 (tag `v1.0.0`) relied on the Buttons and Templater plugins and broke on Obsidian 1.15. Version 2 fixes it and needs neither plugin. See [Fixing the Obsidian 1.15 breakage](#fixing-the-obsidian-115-breakage-v1--v2).
>
> **Buttons show "custom view not found" on your phone?** You're on v2.0, whose script file isn't copied by Obsidian Sync's default settings. Upgrade to v2.1 with the same migration script; see [v2.1: Obsidian Sync fix](#v21-obsidian-sync-fix).


![Hub note showing live stats, workout type buttons, and progress charts](resources/hub-note.png)
*The hub note: session count, running total, and plateau alert at the top; one button per workout type; progress charts below.*

---

## Required plugins

| Plugin | Author | Purpose |
|--------|--------|---------|
| [Dataview](https://github.com/blacksmithgu/obsidian-dataview) | blacksmithgu | Create/Finish buttons, querying workout history, stats |
| [Charts](https://github.com/phibr0/obsidian-charts) | phibr0 | Rendering progress charts |
| [Tasks](https://github.com/obsidian-tasks-group/obsidian-tasks) | obsidian-tasks-group | *Optional:* adds `✅ YYYY-MM-DD` completion stamps when you check a station |

All are available in the Obsidian Community Plugins browser. Everything works the same on desktop and mobile, and with Obsidian Sync's default settings.

Earlier versions used the Buttons and Templater plugins. They are no longer needed: the buttons are now plain DataviewJS, which avoids the "There was an error! Maybe the file already exists?" failure that Buttons started throwing on Obsidian 1.15.

---

## Plugin settings

### Dataview
- **Enable JavaScript Queries**: on (required for the buttons, stats and charts)
- **Enable Inline Queries**: optional, not used by this system

### Charts, Tasks
No special settings required beyond installation.

---

## Installation

1. Copy the following into your vault, preserving the folder structure:

```
Fitness/
  Workouts.md        ← hub note: workout definitions, buttons, stats, charts
  Scripts/
    workout.md       ← create/finish logic: a note holding the script in a code block
  Workouts/          ← workout notes are created here automatically
```

2. Install and enable Dataview and Charts (and Tasks if you want completion stamps).

3. In Dataview settings, enable **JavaScript Queries**.

4. Open `Fitness/Workouts.md`. The three bold summary lines at the top will populate once you have workout notes in the folder.

The script lives in a note, not a `.js` file, because Obsidian Sync skips `.js` files unless "Sync all other types" is on. Each button is a short `dataviewjs` block that loads the code block from `workout.md` and runs it.

If you keep the files somewhere else, change the path in each button's first line and pass the locations as options, e.g. `await run(dv, { action: "create", type: "Cardio", hub: "Gym/Hub.md", folder: "Gym/Log", script: "Gym/workout.md" });`.

If you used version 1, see [Fixing the Obsidian 1.15 breakage](#fixing-the-obsidian-115-breakage-v1--v2) instead: the migration script does all of this for you.

---

## How to design workouts

All workout types are defined in `Workouts.md`. Each type is a `##` section containing a table of exercises.

### Adding an exercise to an existing type

Add a row to the table in the relevant section. The column header format is:

```
| Exercise | Weight [kg] | Reps [reps] | Sets [sets] |
```

The bracketed annotation (`[kg]`, `[reps]`, etc.) defines the frontmatter key suffix that will be written for that column. The first column is always the exercise name, and its bracketed annotation is the exercise key used throughout the system:

```
| Lat Pulldown [lat_pulldown] | 68 | 10 | 4 |
```

Blank cells produce no frontmatter key, which is how optional columns work (e.g. Planks has a duration but no reps).

### Adding a new workout type

Add a new `##` section to `Workouts.md` with a table following the format above, and a button block under the heading:

~~~
```dataviewjs
const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
await run(dv, { action: "create", type: "Type Name" });
```
~~~

where `"Type Name"` exactly matches the `##` heading. The first line is the same in every button; copy it from an existing one. The filename prefix is derived from the heading (`'Lower Body'` → `lower-body-2026-05-14.md`) and the stats block picks up new types automatically.

### Columns and units

The unit in each column header becomes part of the frontmatter key:

| Header | Key suffix | Example key |
|--------|-----------|-------------|
| `Weight [kg]` | `_kg` | `lat_pulldown_kg` |
| `Reps [reps]` | `_reps` | `lat_pulldown_reps` |
| `Sets [sets]` | `_sets` | `lat_pulldown_sets` |
| `Distance [km]` | `_km` | `running_km` |
| `Speed [km/h]` | `_km_h` | `running_km_h` |
| `Duration [s]` | `_s` | `planks_s` |

Slashes in units are converted to underscores (`km/h` → `km_h`).

---

## How to do a workout

1. Open `Fitness/Workouts.md` and press the **Create Workout** button for the type you want. A new dated note is created in `Fitness/Workouts/` and opened automatically. If today's note for that type already exists, it is opened instead.

![Workout note with pre-filled checkboxes ready to be worked through](resources/workout-in-progress.png)
*A freshly created workout note: each station pre-filled from your current targets in `Workouts.md`.*

2. Work through your exercises. Each station is a checkbox pre-filled with your target values:
   ```
   - [ ] **Lat Pulldown [lat_pulldown]:** 68 kg, 10 reps, 4 sets
   ```
   Check the box when done. If you deviated from the target (different weight, fewer sets), edit the values on the line before checking. Comma decimals (`72,5 kg`) are fine.

3. When finished, press **Finish Workout**. The script:
   - Reads every checked item and writes the actual values to `done:` frontmatter
   - Marks any unchecked items as `[-]` (cancelled)
   - Expands the Notes callout and records any deviations from `plan:` or cancelled exercises

   The button then reads **Update Finished Workout**. If you fix a value or check a cancelled station afterwards, press it again: `done:` and the Notes summary are recomputed rather than duplicated.

   The finish button is this block, which every new workout note includes:
   ~~~
   ```dataviewjs
   const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
   await run(dv, { action: "finish" });
   ```
   ~~~

The `plan:` frontmatter (written on creation) records what you intended. The `done:` frontmatter (written on finish) records what you actually did. Differences between the two are deviations.

![Finished workout note with Notes callout expanded showing deviations and cancelled exercises](resources/workout-finished.png)
*After pressing Finish Workout: checked items are written to `done:` frontmatter, cancelled items marked `[-]`, and any deviations summarized in the Notes callout.*

---

## Frontmatter structure

Each workout note has this structure:

```yaml
---
date: 2026-05-14
type: upper-body
plan:
  lat_pulldown_kg: 68
  lat_pulldown_reps: 10
  lat_pulldown_sets: 4
  chest_fly_kg: 75
  ...
done:
  lat_pulldown_kg: 70      # you went heavier
  lat_pulldown_reps: 10
  lat_pulldown_sets: 4
  chest_fly_kg: 75
  ...                      # cancelled exercises are absent from done:
---
```

- `type` is the kebab-case prefix derived from the section heading
- `plan` is set on creation; `done` is set on finish
- A key present in `plan` but absent from `done` means that exercise was cancelled
- A value in `done` that differs from `plan` is a deviation

---

## Querying data with DataviewJS

### Basic pattern

```javascript
const pages = dv.pages('"Fitness"')          // all notes in Fitness/ and subfolders (recursive)
    .where(p => p.type === "upper-body" && p.done)
    .sort(p => p.date, "asc")
    .array();
```

### Accessing nested frontmatter

Nested YAML objects (`plan:`, `done:`) are accessible as plain properties:

```javascript
p.done.lat_pulldown_kg   // number
p.plan.lat_pulldown_sets // number
```

### Common patterns

**All values for one exercise over time:**
```javascript
pages.map(p => ({ date: p.date, kg: p.done.lat_pulldown_kg }))
```

**All-time PR for a field:**
```javascript
Math.max(...pages.map(p => p.done.lat_pulldown_kg ?? 0))
```

**Total volume (reps × sets) per session:**
```javascript
pages.map(p => Number(p.done.pushups_reps) * Number(p.done.pushups_sets))
```

**Cumulative total:**
```javascript
let cum = 0;
const cumulative = values.map(v => (cum += v));
```

**Sessions in the last N days:**
```javascript
const cutoff = dv.date("today").minus({ days: 90 });
dv.pages('"Fitness"').where(p => p.date >= cutoff)
```

### Rendering a chart

Pass a [Chart.js](https://www.chartjs.org/docs/) config object to `window.renderChart()`:

```javascript
window.renderChart({
    type: "line",
    data: {
        labels: pages.map(p => p.date.toFormat("d MMM yy")),
        datasets: [{
            label: "Distance (km)",
            data: pages.map(p => p.done.running_km),
            borderColor: "rgba(37, 99, 235, 0.9)",
            backgroundColor: "rgba(37, 99, 235, 0.15)",
            fill: true,
            tension: 0.3,
            pointRadius: 3,
            borderWidth: 2
        }]
    },
    options: {
        scales: {
            y: { min: 0, title: { display: true, text: "km" } }
        }
    }
}, this.container);
```

**Tips:**
- Use `rgba()` for colors; CSS variable approaches are unreliable in DataviewJS context
- Check `document.body.classList.contains("theme-dark")` to pick light/dark variants
- For dual-axis charts, assign `yAxisID: "y"` and `yAxisID: "y1"` to datasets and define both axes in `options.scales`
- Set `order: 1` on the dataset you want rendered on top (lower = on top)
- `pointRadius: 0` on lines with many data points avoids visual clutter
- `autoSkip: true` with `maxTicksLimit` on the x-axis prevents label crowding

---

## Fixing the Obsidian 1.15 breakage (v1 → v2)

### What happened

Version 1 created workouts through a chain of three plugins. Pressing **Create Workout** made the Buttons plugin create a placeholder note and run Templater on it. Templater's "trigger on new file creation" then ran on the same note a second time, the script renamed the file mid-flight, and a timer patched the finish button into the note half a second later. **Finish Workout** was a Buttons command that ran Templater on the open note, which then wrote the results after another timer.

After Obsidian 1.15, this chain fails. On mobile, pressing **Create Workout** shows:

> There was an error! Maybe the file already exists?

That message is a catch-all from the Buttons plugin: it appears for *any* error during note creation, not just an existing file. The Buttons plugin is no longer maintained, so it is unlikely to be fixed upstream.

The timers had also been causing occasional silent damage before 1.15:

- **Duplicated workout notes:** a note's body appears twice, with a `done:` block stuck inside the first Notes callout instead of the frontmatter. These workouts are missing from the charts and stats.
- **Stray `done: {}`:** pressing Finish while a different note was active could add an empty `done: {}` frontmatter key to that other note.

### What changed in v2

- **No Buttons or Templater dependency.** Both buttons are now ordinary `dataviewjs` blocks that run one script, kept in `Fitness/Scripts/workout.md` (a `.js` file in v2.0; see below). Only Dataview (with JavaScript Queries on) and Charts are required; Tasks is optional.
- **No timers or race conditions.** Notes are created in a single write; finishing uses Obsidian's atomic frontmatter and file-processing APIs, after saving any unsaved edits in the open note.
- **Create opens today's note if it already exists** instead of failing.
- **Finish can be pressed again** ("Update Finished Workout") after fixing a value or checking a cancelled station; results are recomputed, not duplicated.
- **Comma decimals** (`72,5 kg`) are accepted.
- **Adding a workout type** is now just a table and a one-line button block; the stats block discovers types automatically.
- **Your data format is unchanged.** `plan:`/`done:` frontmatter and file names are the same, so existing notes, charts and queries keep working.

### How to get it working again

1. **Back up your vault** (or make sure it is under version control or a sync service with history).
2. **Close Obsidian** on the computer you'll run the migration from, and let any sync service finish.
3. Download this repository (`git clone`, or the source zip from the [latest release](https://github.com/ryneches/obsidian_fitness_tracker/releases/latest)).
4. Run the migration with `--dry-run` first to see what it will change. It needs Python 3.8 or newer and nothing else:

   ```bash
   python3 migrate.py /path/to/your/vault --dry-run
   ```

   On Windows use `py migrate.py C:\path\to\vault --dry-run`.

5. If the list looks right, run it for real:

   ```bash
   python3 migrate.py /path/to/your/vault
   ```

6. Open Obsidian, check that Dataview's **Enable JavaScript Queries** setting is on, and press a **Create Workout** button.
7. Optionally uninstall **Buttons**, and **Templater** if nothing else in your vault uses it.

The migration:

- installs `Fitness/Scripts/workout.md`
- replaces the Buttons blocks (or v2.0 `dv.view` buttons) in your hub note with the current DataviewJS buttons, keeping your exercise tables and targets as they are
- replaces the old Finish button in every workout note, and adds one to unfinished notes
- repairs notes damaged by the duplicate-write bug described above
- removes stray empty `done: {}` keys from non-workout notes
- removes the old `Create * Workout` templates, `createWorkout.js`/`finishWorkout.js` and v2.0's `workout.js`, found by their contents

Every changed or removed file is copied first to `.workout-migration-backup-<timestamp>/` in your vault. Obsidian hides that folder; delete it once you're happy. Running the script twice is safe: the second run reports nothing to do.

If your hub note or workout folder isn't in the default location, pass `--hub` and `--folder` (and optionally `--script` for where to install the script note):

```bash
python3 migrate.py ~/Vault --hub "Gym/Hub.md" --folder "Gym/Log" --script "Gym/Scripts/workout.md"
```

The migrated buttons will include those paths automatically.

If you only use Obsidian on mobile and can't run Python, follow the manual steps in [Installation](#installation): copy `Fitness/Scripts/workout.md` into your vault and replace each `button` block with the `dataviewjs` blocks shown above. Old finished notes keep their data either way.

If you prefer to stay on version 1, check out the `v1.0.0` tag. It will not work on Obsidian 1.15 or later.

### v2.1: Obsidian Sync fix

v2.0 kept the script in `Fitness/Scripts/workout.js`. Obsidian Sync only copies notes, images, audio, video, PDFs and canvases by default; other file types, including `.js`, are skipped unless **Sync all other types** is turned on. With the default settings, the buttons worked on the computer where you installed v2.0 but showed a Dataview "custom view not found" error on your other devices.

Don't turn on "Sync all other types" to fix this: it copies every non-note file in your vault to every device. v2.1 instead stores the script in a note, `Fitness/Scripts/workout.md`, which Sync always copies. If a button shows "Workout tracker script … not found on this device. Has it synced yet?", the note hasn't reached that device yet: wait for Sync to finish and reopen the note.

To upgrade from v2.0, run the same migration (`--dry-run` first). It installs `workout.md`, rewrites the buttons in your hub note and workout notes to load it, and removes `workout.js`. If you migrated from v1 with v2.0 and the old `createWorkout.js`/`finishWorkout.js` have since come back (this happens if "Sync all other types" was ever turned on, because Sync still had copies), the migration removes them again.
