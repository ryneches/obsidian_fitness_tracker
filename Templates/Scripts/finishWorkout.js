// finishWorkout.js
// Move to: Templates/Scripts/finishWorkout.js

async function finishWorkout(tp) {
    const file = app.workspace.getActiveFile();
    if (!file) { new Notice('No active file.'); return; }

    // Capture content NOW via tp.file.content (the pre-processing snapshot).
    // app.vault.read() would race with Templater's own write, so we don't use it here.
    const original = tp.file.content;

    const cache = app.metadataCache.getFileCache(file);
    const plan = cache?.frontmatter?.plan || {};

    const done = {};
    const deviations = [];
    const cancelledNames = [];
    const cancelledKeys = [];

    // Checked items — with or without a Tasks ✅ completion stamp.
    const checkedRe = /^- \[x\] \*\*(.+?) \[([^\]]+)\]:\*\* (.+?)(?:\s+✅.*)?$/gm;
    for (const m of original.matchAll(checkedRe)) {
        const [, , key, valueStr] = m;
        const values = parseValueString(valueStr, key);
        Object.assign(done, values);
        for (const [field, actual] of Object.entries(values)) {
            const planned = plan[field];
            if (planned !== undefined && String(planned) !== String(actual)) {
                deviations.push(`${field}: ${planned} → ${actual}`);
            }
        }
    }

    // Unchecked items.
    const uncheckedRe = /^- \[ \] \*\*(.+?) \[([^\]]+)\]:\*\*/gm;
    for (const m of original.matchAll(uncheckedRe)) {
        cancelledNames.push(m[1]);
        cancelledKeys.push(m[2]);
    }

    // Defer all file writes until after Templater has finished writing its result.
    setTimeout(async () => {
        // Step 1: update the done section in frontmatter.
        await app.fileManager.processFrontMatter(file, (fm) => {
            fm.done = done;
        });

        // Step 2: read the now-current file content and apply body changes.
        let updated = await app.vault.read(file);

        for (const key of cancelledKeys) {
            const esc = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            updated = updated.replace(
                new RegExp(`^(- )\\[ \\]( \\*\\*[^\\[]+\\[${esc}\\].*)$`, 'm'),
                '$1[-]$2'
            );
        }

        // Insert deviation/cancellation notes inside the Notes callout.
        const noteLines = [];
        if (deviations.length > 0) noteLines.push(`**Deviations:** ${deviations.join('; ')}`);
        if (cancelledNames.length > 0) noteLines.push(`**Cancelled:** ${cancelledNames.join(', ')}`);
        if (noteLines.length > 0) {
            updated = updated.replace(
                /^> \[!note\]- Notes\n/m,
                `> [!note]+ Notes\n${noteLines.map(l => '> ' + l).join('\n')}\n`
            );
        }

        await app.vault.modify(file, updated);
        new Notice('Workout finished! ✅');
    }, 300);
}

function parseValueString(valueStr, exerciseKey) {
    const result = {};
    const re = /([\d.]+)\s*([a-zA-Z][a-zA-Z/]*)/g;
    for (const m of valueStr.matchAll(re)) {
        const unitKey = m[2].toLowerCase().replace(/\//g, '_');
        result[`${exerciseKey}_${unitKey}`] = parseFloat(m[1]);
    }
    return result;
}

module.exports = finishWorkout;
