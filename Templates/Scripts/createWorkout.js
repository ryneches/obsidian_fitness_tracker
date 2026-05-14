// createWorkout.js
// Move to: Templates/Scripts/createWorkout.js
//
// Called by shim templates as: tR += await tp.user.createWorkout(tp, 'Section Name')

async function createWorkout(tp, sectionName) {
    const date = tp.date.now('YYYY-MM-DD');
    const prefix = sectionName.toLowerCase().replace(/\s+/g, '-');
    const targetPath = `Fitness/Workouts/${prefix}-${date}.md`;

    await tp.file.rename(`${prefix}-${date}`);

    const hubFile = app.vault.getAbstractFileByPath('Fitness/Workouts.md');
    if (!hubFile) { new Notice('Could not find Fitness/Workouts.md'); return ''; }

    const hubContent = await app.vault.read(hubFile);
    const section = extractSection(hubContent, sectionName);
    if (!section) { new Notice(`Section "${sectionName}" not found in Workouts.md`); return ''; }

    const tables = parseTables(section);
    if (tables.length === 0) { new Notice(`No tables found in section "${sectionName}"`); return ''; }

    const plan = {};
    const checklistLines = [];

    for (const table of tables) {
        for (const row of table.rows) {
            const exerciseCell = row[0];
            const keyMatch = exerciseCell.match(/\[([^\]]+)\]/);
            if (!keyMatch) continue;

            const exerciseKey = keyMatch[1];
            const exerciseName = exerciseCell.replace(/\s*\[[^\]]+\]/, '').trim();
            const valueParts = [];

            for (let i = 0; i < table.dataHeaders.length; i++) {
                const raw = (row[i + 1] || '').trim();
                if (!raw) continue;
                const { display, key } = table.dataHeaders[i];
                const parsed = parseFloat(raw);
                plan[`${exerciseKey}_${key}`] = isNaN(parsed) ? raw : parsed;
                valueParts.push(`${raw} ${display}`);
            }

            if (valueParts.length > 0) {
                checklistLines.push(
                    `- [ ] **${exerciseName} [${exerciseKey}]:** ${valueParts.join(', ')}`
                );
            }
        }
    }

    const planLines = Object.entries(plan)
        .map(([k, v]) => `  ${k}: ${v}`)
        .join('\n');

    const noteContent = [
        '---',
        `date: ${date}`,
        `type: ${prefix}`,
        'plan:',
        planLines,
        '---',
        '',
        `# ${sectionName} Workout`,
        `Date: ${tp.date.now('DD-MM-YYYY')}`,
        'Tags: #life #health',
        '',
        '### Stations',
        '',
        ...checklistLines,
        '',
        '---',
        '```button',
        'name Finish Workout',
        'type command',
        'action Templater: Replace templates in the active file',
        '```',
        '',
        '> [!note]- Notes',
        '>',
        '',
    ].join('\n');

    // Insert the finish block inside the Notes callout after a short delay so
    // the auto-trigger on note creation fires first (finding nothing to process).
    // vault.modify does not re-trigger "new file creation".
    setTimeout(async () => {
        const f = app.vault.getAbstractFileByPath(targetPath);
        if (!f) return;
        const existing = await app.vault.read(f);
        const updated = existing.replace(
            /^> \[!note\]- Notes\n>/m,
            '> [!note]- Notes\n> <%* await tp.user.finishWorkout(tp) -%>'
        );
        await app.vault.modify(f, updated);
    }, 500);

    return noteContent;
}

function extractSection(content, sectionName) {
    const escaped = sectionName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const startRe = new RegExp(`^## ${escaped}\\s*$`, 'm');
    const startIdx = content.search(startRe);
    if (startIdx === -1) return null;

    const tail = content.slice(startIdx);
    const nextHeading = tail.slice(3).search(/^## /m);
    return nextHeading === -1 ? tail : tail.slice(0, nextHeading + 3);
}

function parseTables(content) {
    const tables = [];
    const lines = content.split('\n');
    let tableLines = [];

    for (const line of lines) {
        if (line.trim().startsWith('|')) {
            tableLines.push(line);
        } else {
            if (tableLines.length >= 3) tables.push(parseTable(tableLines));
            tableLines = [];
        }
    }
    if (tableLines.length >= 3) tables.push(parseTable(tableLines));
    return tables;
}

function parseTable(lines) {
    const splitRow = line => line.split('|').slice(1, -1).map(c => c.trim());
    const headerCells = splitRow(lines[0]);
    const rows = lines.slice(2).map(splitRow);

    const dataHeaders = headerCells.slice(1).map(cell => {
        const match = cell.match(/\[([^\]]+)\]/);
        const annotation = match ? match[1] : cell.trim();
        const key = annotation.toLowerCase().replace(/\//g, '_').replace(/\s+/g, '_');
        return { display: annotation, key };
    });

    return { dataHeaders, rows };
}

module.exports = createWorkout;
