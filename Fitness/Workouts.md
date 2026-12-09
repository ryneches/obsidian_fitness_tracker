# Workouts

```dataviewjs
const today = dv.date("today");
const weekStart = today.startOf("week");
const ninetyAgo = today.minus({ days: 90 });
const all = dv.pages('"Fitness"').where(p => p.date != null && p.type);

// Sessions this week vs goal of 5
const thisWeek = all.where(p => p.date >= weekStart).length;

// Total km run in last 90 days
const runKm = all
    .where(p => p.type === "cardio" && p.done && p.date >= ninetyAgo)
    .array()
    .reduce((sum, p) => sum + (Number(p.done.running_km) || 0), 0);

// Most plateaued: type where the longest time has passed since any metric hit a new all-time high
const types = [...new Set(all.where(p => p.type).map(p => p.type).array())];
let plateauType = null;
let longestGapDays = -1;

for (const type of types) {
    const pages = all.where(p => p.type === type && p.done).sort(p => p.date, "asc").array();
    if (pages.length === 0) continue;

    const maxSeen = {};
    let lastPRDate = null;

    for (const page of pages) {
        let pr = false;
        for (const [k, v] of Object.entries(page.done || {})) {
            const n = Number(v);
            if (!isNaN(n) && (!(k in maxSeen) || n > maxSeen[k])) {
                maxSeen[k] = n;
                pr = true;
            }
        }
        if (pr) lastPRDate = page.date;
    }

    if (lastPRDate) {
        const gap = Math.round(today.diff(lastPRDate, "days").days);
        if (gap > longestGapDays) { longestGapDays = gap; plateauType = type; }
    }
}

const typeName = plateauType
    ? plateauType.replace(/-/g, " ").replace(/\b\w/g, c => c.toUpperCase())
    : "N/A";

dv.paragraph(`**${thisWeek}/5** workouts this week`);
dv.paragraph(`**${runKm.toFixed(1)} km** in the last 90 days`);
dv.paragraph(plateauType
    ? `Most plateaued: **${typeName}**, no new record in ${longestGapDays} days`
    : "Most plateaued: **N/A**");
```

---

## Upper Body

```dataviewjs
const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
await run(dv, { action: "create", type: "Upper Body" });
```

| Exercise | Weight [kg] | Reps [reps] | Sets [sets] |
| -------- | ----------- | ----------- | ----------- |
| Lat Pulldown [lat_pulldown] | 68 | 10 | 4 |
| Chest Fly [chest_fly] | 75 | 10 | 4 |
| Machine Row [machine_row] | 90 | 10 | 4 |
| Machine Press [machine_press] | 75 | 10 | 4 |
| Shoulder Raise [shoulder_raise] | 40 | 20 | 5 |
| Crunch [crunch] | 75 | 40 | 2 |

## Lower Body

```dataviewjs
const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
await run(dv, { action: "create", type: "Lower Body" });
```

| Exercise | Weight [kg] | Reps [reps] | Sets [sets] |
| -------- | ----------- | ----------- | ----------- |
| Leg Press [leg_press] | 170 | 15 | 5 |
| Calf Raise [calf_raise] | 170 | 20 | 5 |
| Quad Raise [quad_raise] | 82 | 10 | 4 |
| Hamstring Curl [hamstring_curl] | 39 | 10 | 3 |

## Cardio

```dataviewjs
const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
await run(dv, { action: "create", type: "Cardio" });
```

| Exercise | Distance [km] | Speed [km/h] |
| -------- | ------------- | ------------ |
| Running [running] | 3.5 | 9.5 |

## Home

```dataviewjs
const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("Fitness/Scripts/workout.md"))?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? "throw new Error('Workout tracker script Fitness/Scripts/workout.md not found on this device. Has it synced yet?')");
await run(dv, { action: "create", type: "Home" });
```

| Exercise | Reps [reps] | Sets [sets] | Duration [s] |
| -------- | ----------- | ----------- | ------------ |
| Pushups [pushups] | 25 | 3 | |
| Crunches [crunches] | 25 | 2 | |
| Planks [planks] | | 3 | 30 |

---
## Recent Workouts

```dataview
TABLE date, type
FROM "Fitness"
WHERE date != null
SORT date DESC
LIMIT 10
```

---
## Running

```dataviewjs
const pages = dv.pages('"Fitness"')
    .where(p => p.type === "cardio" && p.done && p.done.running_km)
    .sort(p => p.date, "asc")
    .array();

const labels = pages.map(p => p.date.toFormat("d MMM yy"));
const distances = pages.map(p => Number(p.done.running_km));

let cum = 0;
const cumulative = distances.map(d => Math.round((cum += d) * 10) / 10);

const dark = document.body.classList.contains("theme-dark");
const c1      = dark ? "rgba(96, 165, 250, 0.75)" : "rgba(37, 99, 235, 0.75)";
const c1border= dark ? "rgba(96, 165, 250, 0.75)"    : "rgba(37, 99, 235, 1)";
const c2      = dark ? "rgba(251, 146, 60, 0.75)"    : "rgba(234, 88, 12, 1)";
const c2fill  = dark ? "rgba(251, 146, 60, 0.15)" : "rgba(234, 88, 12, 0.15)";

window.renderChart({
    type: "bar",
    data: {
        labels,
        datasets: [
            {
                label: "Session (km)",
                data: distances,
                backgroundColor: c1,
                borderColor: c1border,
                borderWidth: 1,
                order: 2,
                yAxisID: "y"
            },
            {
                label: "Cumulative (km)",
                data: cumulative,
                type: "line",
                borderColor: c2,
                backgroundColor: c2fill,
                fill: true,
                tension: 0.4,
                pointRadius: 0,
                borderWidth: 2,
                order: 1,
                yAxisID: "y1"
            }
        ]
    },
    options: {
        responsive: true,
        interaction: { mode: "index", intersect: false },
        scales: {
            x: {
                ticks: { maxRotation: 90, autoSkip: true, maxTicksLimit: 18 }
            },
            y: {
                type: "linear",
                position: "left",
                title: { display: true, text: "km" },
                min: 0
            },
            y1: {
                type: "linear",
                position: "right",
                title: { display: true, text: "total km" },
                min: 0,
                grid: { drawOnChartArea: false }
            }
        }
    }
}, this.container);
```

---
## Pushups

```dataviewjs
const pages = dv.pages('"Fitness"')
    .where(p => p.type === "home" && p.done && p.done.pushups_reps)
    .sort(p => p.date, "asc")
    .array();

const labels = pages.map(p => p.date.toFormat("d MMM yy"));
const volume = pages.map(p => Number(p.done.pushups_reps) * Number(p.done.pushups_sets));

const dark = document.body.classList.contains("theme-dark");
const c1     = dark ? "rgba(134, 239, 172, 0.9)"  : "rgba(22, 163, 74, 0.9)";
const c1fill = dark ? "rgba(134, 239, 172, 0.15)" : "rgba(22, 163, 74, 0.15)";

window.renderChart({
    type: "line",
    data: {
        labels,
        datasets: [{
            label: "Pushups (total reps)",
            data: volume,
            borderColor: c1,
            backgroundColor: c1fill,
            fill: true,
            tension: 0.3,
            pointRadius: 3,
            pointHoverRadius: 5,
            borderWidth: 2
        }]
    },
    options: {
        responsive: true,
        scales: {
            x: { ticks: { maxRotation: 90, autoSkip: true, maxTicksLimit: 18 } },
            y: { min: 0, title: { display: true, text: "total reps" } }
        }
    }
}, this.container);
```

