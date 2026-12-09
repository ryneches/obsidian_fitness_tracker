# Workout tracker script

This note holds the code behind the **Create Workout** and **Finish Workout** buttons in the hub note and in each workout note. The buttons load and run the `js` code block below.

It is stored as a note rather than a `.js` file so that Obsidian Sync copies it to every device with its default settings. Leave it in place, and edit with care: a mistake here breaks every button.

Source and documentation: https://github.com/ryneches/obsidian_fitness_tracker

```js
// Renders the "Create Workout" and "Finish Workout" buttons.
//
// Usage (in a dataviewjs block; see loaderBlock() below):
//   const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
//   await run(dv, { action: "create", type: "Upper Body" });   // or { action: "finish" }
//
// Optional input keys: hub    (default "Fitness/Workouts.md": where the workout tables live)
//                      folder (default "Fitness/Workouts": where workout notes are created)
//                      script (default "Fitness/Scripts/workout.md": this note)
//
// Only the Obsidian and Dataview APIs are used: no Buttons plugin, no Templater,
// no timers. Each file write is a single atomic operation.

const app = dv.app;
const opts = Object.assign(
    { hub: "Fitness/Workouts.md", folder: "Fitness/Workouts", script: "Fitness/Scripts/workout.md" },
    input || {}
);

const notify = (msg) => (typeof Notice === "function" ? new Notice(msg) : console.log(msg));
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// Written as "\x60" so this code never contains a literal fence that would end its code block.
const FENCE = "\x60\x60\x60";

// The dataviewjs block that loads and runs this script. migrate.py writes the same text.
function loaderBlock(args) {
    return [
        FENCE + "dataviewjs",
        String.raw`const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("${opts.script}"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script ${opts.script} not found on this device. Has it synced yet?')");`,
        `await run(dv, ${args});`,
        FENCE,
    ].join("\n");
}

// ---------------------------------------------------------------------------
// Hub parsing
// ---------------------------------------------------------------------------

function extractSection(content, sectionName) {
    const startRe = new RegExp(`^## ${escapeRe(sectionName)}\\s*$`, "m");
    const startIdx = content.search(startRe);
    if (startIdx === -1) return null;
    const tail = content.slice(startIdx);
    const next = tail.slice(3).search(/^## /m);
    return next === -1 ? tail : tail.slice(0, next + 3);
}

function parseTable(lines) {
    const splitRow = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
    const headerCells = splitRow(lines[0]);
    const rows = lines.slice(2).map(splitRow);
    const dataHeaders = headerCells.slice(1).map((cell) => {
        const m = cell.match(/\[([^\]]+)\]/);
        const display = m ? m[1] : cell;
        const key = display.toLowerCase().replace(/\//g, "_").replace(/\s+/g, "_");
        return { display, key };
    });
    return { dataHeaders, rows };
}

function parseTables(content) {
    const tables = [];
    let buf = [];
    for (const line of content.split("\n")) {
        if (line.trim().startsWith("|")) {
            buf.push(line);
        } else {
            if (buf.length >= 3) tables.push(parseTable(buf));
            buf = [];
        }
    }
    if (buf.length >= 3) tables.push(parseTable(buf));
    return tables;
}

// ---------------------------------------------------------------------------
// Create
// ---------------------------------------------------------------------------

function buildWorkout(sectionName, section, date) {
    const prefix = sectionName.toLowerCase().replace(/\s+/g, "-");
    const plan = {};
    const stations = [];

    for (const table of parseTables(section)) {
        for (const row of table.rows) {
            const keyMatch = (row[0] || "").match(/\[([^\]]+)\]/);
            if (!keyMatch) continue;
            const exKey = keyMatch[1];
            const exName = row[0].replace(/\s*\[[^\]]+\]/, "").trim();
            const parts = [];
            table.dataHeaders.forEach(({ display, key }, i) => {
                const raw = (row[i + 1] || "").trim();
                if (!raw) return;
                const n = parseFloat(raw);
                plan[`${exKey}_${key}`] = isNaN(n) ? raw : n;
                parts.push(`${raw} ${display}`);
            });
            if (parts.length) stations.push(`- [ ] **${exName} [${exKey}]:** ${parts.join(", ")}`);
        }
    }

    const content = [
        "---",
        `date: ${date.toFormat("yyyy-MM-dd")}`,
        `type: ${prefix}`,
        "plan:",
        ...Object.entries(plan).map(([k, v]) => `  ${k}: ${v}`),
        "---",
        "",
        `# ${sectionName} Workout`,
        `Date: ${date.toFormat("dd-MM-yyyy")}`,
        "Tags: #life #health",
        "",
        "### Stations",
        "",
        ...stations,
        "",
        "---",
        loaderBlock('{ action: "finish" }'),
        "",
        "> [!note]- Notes",
        ">",
        "",
    ].join("\n");

    return { prefix, content, count: stations.length };
}

async function ensureFolder(path) {
    if (!app.vault.getAbstractFileByPath(path)) await app.vault.createFolder(path);
}

async function createWorkout(sectionName) {
    const date = dv.luxon.DateTime.now();
    const prefix = sectionName.toLowerCase().replace(/\s+/g, "-");
    const path = `${opts.folder}/${prefix}-${date.toFormat("yyyy-MM-dd")}.md`;

    let file = app.vault.getAbstractFileByPath(path);
    if (file) {
        notify(`Today's ${sectionName} workout already exists; opening it.`);
    } else {
        const hub = app.vault.getAbstractFileByPath(opts.hub);
        if (!hub) return notify(`Could not find ${opts.hub}`);
        const section = extractSection(await app.vault.read(hub), sectionName);
        if (!section) return notify(`Section "## ${sectionName}" not found in ${opts.hub}`);
        const built = buildWorkout(sectionName, section, date);
        if (!built.count) return notify(`No exercises found in section "${sectionName}"`);
        await ensureFolder(opts.folder);
        file = await app.vault.create(path, built.content);
    }
    await app.workspace.getLeaf(false).openFile(file);
}

// ---------------------------------------------------------------------------
// Finish
// ---------------------------------------------------------------------------

function parseValueString(valueStr, exKey) {
    const result = {};
    // Accepts "3.5 km", "3,5 km" (comma decimals from mobile keyboards) and "km/h".
    const re = /(\d+(?:[.,]\d+)?)\s*([a-zA-Z][a-zA-Z/]*)/g;
    for (const m of valueStr.matchAll(re)) {
        const unit = m[2].toLowerCase().replace(/\//g, "_");
        result[`${exKey}_${unit}`] = parseFloat(m[1].replace(",", "."));
    }
    return result;
}

// Flush any unsaved editor changes for this file so we read what is on screen.
async function flushEditors(file) {
    for (const leaf of app.workspace.getLeavesOfType("markdown")) {
        const view = leaf.view;
        if (view?.file?.path === file.path && typeof view.save === "function") await view.save();
    }
}

async function finishWorkout(file) {
    await flushEditors(file);
    const content = await app.vault.read(file);
    const plan = app.metadataCache.getFileCache(file)?.frontmatter?.plan || {};

    const done = {};
    const deviations = [];
    const cancelled = [];

    // Checked (with or without a Tasks "✅ date" stamp).
    const checkedRe = /^\s*- \[[xX]\] \*\*(.+?) \[([^\]]+)\]:\*\* (.+?)(?:\s+✅.*)?$/gm;
    for (const m of content.matchAll(checkedRe)) {
        const values = parseValueString(m[3], m[2]);
        Object.assign(done, values);
        for (const [field, actual] of Object.entries(values)) {
            const planned = plan[field];
            if (planned !== undefined && String(Number(planned)) !== String(actual)) {
                deviations.push(`${field}: ${planned} → ${actual}`);
            }
        }
    }

    // Unchecked, or already cancelled by an earlier finish.
    const openRe = /^\s*- \[[ -]\] \*\*(.+?) \[([^\]]+)\]:\*\*/gm;
    for (const m of content.matchAll(openRe)) cancelled.push({ name: m[1], key: m[2] });

    await app.fileManager.processFrontMatter(file, (fm) => {
        fm.done = done;
    });

    await app.vault.process(file, (text) => {
        for (const { key } of cancelled) {
            text = text.replace(
                new RegExp(`^(\\s*- )\\[ \\]( \\*\\*[^\\n]*?\\[${escapeRe(key)}\\]:\\*\\*.*)$`, "m"),
                "$1[-]$2"
            );
        }
        // Rewrite the Notes callout summary, replacing any summary from an earlier finish.
        text = text.replace(/^> \*\*(Deviations|Cancelled):\*\*.*\n/gm, "");
        const lines = [];
        if (deviations.length) lines.push(`> **Deviations:** ${deviations.join("; ")}`);
        if (cancelled.length) lines.push(`> **Cancelled:** ${cancelled.map((c) => c.name).join(", ")}`);
        const header = lines.length ? "> [!note]+ Notes" : null;
        return text.replace(/^> \[!note\][+-]? Notes\n/m, (h) => `${header || h.trimEnd()}\n${lines.map((l) => l + "\n").join("")}`);
    });

    notify("Workout finished! ✅");
}

// ---------------------------------------------------------------------------
// Render
// ---------------------------------------------------------------------------

function button(label, onClick, cta = true) {
    const btn = dv.container.createEl("button", { text: label, cls: cta ? "mod-cta" : "" });
    btn.addEventListener("click", async (evt) => {
        evt.preventDefault();
        evt.stopPropagation();
        btn.disabled = true;
        try {
            await onClick(btn);
        } catch (e) {
            console.error("workout tracker:", e);
            notify(`Workout error: ${e.message || e}`);
        } finally {
            btn.disabled = false;
        }
    });
    return btn;
}

if (opts.action === "create") {
    if (!opts.type) {
        dv.paragraph("⚠️ Workout tracker: `type` is required for action \"create\".");
    } else {
        button("Create Workout", () => createWorkout(opts.type));
    }
} else if (opts.action === "finish") {
    const file = app.vault.getAbstractFileByPath(dv.currentFilePath);
    const finished = !!dv.current()?.done;
    button(finished ? "Update Finished Workout" : "Finish Workout", async (btn) => {
        await finishWorkout(file);
        btn.textContent = "Update Finished Workout";
        btn.removeClass("mod-cta");
    }, !finished);
} else {
    dv.paragraph(`⚠️ Workout tracker: unknown action "${opts.action}".`);
}
```
