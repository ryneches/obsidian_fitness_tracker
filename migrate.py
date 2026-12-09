#!/usr/bin/env python3
"""Migrate an Obsidian vault to the current workout tracker: DataviewJS buttons
that run the script stored in Fitness/Scripts/workout.md.

Upgrades from v1 (Buttons + Templater) and from v2.0 (script in a workout.js
file, which Obsidian Sync does not copy with its default settings).

Usage:
    python3 migrate.py /path/to/vault --dry-run   # show what would change
    python3 migrate.py /path/to/vault             # apply the changes

What it does:
  1. Installs Fitness/Scripts/workout.md from this repository into the vault.
  2. Hub note: replaces each v1 Buttons "Create Workout" block, or v2.0
     dv.view() call, with the current DataviewJS button.
  3. Workout notes: does the same for the "Finish Workout" button, removes
     leftover Templater finish tags, and adds a finish button to unfinished
     notes that have none.
  4. Removes the old script files, identified by their contents: v1's "Create *
     Workout" Templater templates and createWorkout.js / finishWorkout.js, and
     v2.0's workout.js.
  5. Repairs workout notes damaged by a v1 timing race (body written twice, with
     the done: block stuck inside the Notes callout).
  6. Removes a stray empty "done: {}" frontmatter key from non-workout notes
     (left behind when the v1 Finish button ran while another note was active).

Every file that is changed or removed is first copied to a backup folder
(<vault>/.workout-migration-backup-<timestamp>/, hidden from Obsidian).
Running the script again after a successful migration changes nothing.

Close Obsidian (or at least the affected notes) before applying, and let any
sync service finish before reopening it on other devices.

Requires Python 3.8+, standard library only.
"""

import argparse
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
REPO_SCRIPT = REPO_DIR / "Fitness" / "Scripts" / "workout.md"

NL = r"\r?\n"

# A Buttons block that creates a workout note from a "Create <Type> Workout" template.
CREATE_BUTTON_RE = re.compile(
    r"^```button" + NL + r"(?:(?!```).*" + NL + r")*?"
    r"action Create (?P<type>.+?) Workout[ \t]*" + NL +
    r"(?:(?!```).*" + NL + r")*?```[ \t]*(?=\r?$)",
    re.M,
)

# A Buttons block that runs "Templater: Replace templates in the active file".
FINISH_BUTTON_RE = re.compile(
    r"^```button" + NL + r"(?:(?!```).*" + NL + r")*?"
    r"action Templater: Replace templates in the active file[ \t]*" + NL +
    r"(?:(?!```).*" + NL + r")*?```[ \t]*(?=\r?$)",
    re.M,
)

# The Templater tag v1 inserted into the Notes callout of unfinished notes.
FINISH_TAG_RE = re.compile(r"^>[ \t]*<%\*\s*await tp\.user\.finishWorkout\(tp\)\s*-?%>[ \t]*(?=\r?$)", re.M)

# v1 race damage: the Finish script's frontmatter write landed inside the Notes
# callout, so the note reads: frontmatter, body, "> done:" + indented keys + "---",
# then a second, complete copy of the body.
DOUBLE_WRITE_RE = re.compile(r"^> done:[ \t]*\r?\n(?P<done>(?:  \S.*\r?\n)+)---[ \t]*\r?\n", re.M)

NOTES_CALLOUT_RE = re.compile(r"^> \[!note\][+-]? Notes[ \t]*(?=\r?$)", re.M)
FRONTMATTER_RE = re.compile(r"\A---\r?\n(?P<body>.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)

SHIM_RE = re.compile(r"\A\s*<%\*\s*tR\s*\+=\s*await\s+tp\.user\.createWorkout\(tp,\s*['\"][^'\"]+['\"]\)\s*-?%>\s*\Z")
OLD_SCRIPTS = {
    "createWorkout.js": ("module.exports = createWorkout", "v1 Templater user script"),
    "finishWorkout.js": ("module.exports = finishWorkout", "v1 Templater user script"),
    "workout.js": ('Dataview view that renders the "Create Workout"', "v2.0 script (replaced by workout.md)"),
}

# A v2.0 button: await dv.view("Fitness/Scripts/workout", { action: "create", ... })
V2_CALL_RE = re.compile(
    r'^await dv\.view\("[^"\r\n]+", \{ (?P<args>action: "(?:create|finish)"[^\r\n]*?) \}\)[ \t]*(?=\r?$)', re.M)


DEFAULT_HUB = "Fitness/Workouts.md"
DEFAULT_FOLDER = "Fitness/Workouts"
DEFAULT_SCRIPT = "Fitness/Scripts/workout.md"

# Must match loaderBlock() in workout.md exactly.
LOADER = (r'const run = new (async () => {}).constructor("dv", "input", (await dv.io.load("SCRIPT"))'
          r'?.match(/\x60{3}js\r?\n([\s\S]*?)\r?\n\x60{3}/)?.[1] ?? '
          '"throw new Error(\'Workout tracker script SCRIPT not found on this device. Has it synced yet?\')");')


# Any loader line from v2.1 onward, so older loaders can be brought up to date.
LOADER_LINE_RE = re.compile(
    r'^const run = new \(async \(\) => \{\}\)\.constructor\("dv", "input", \(await dv\.io\.load\([^\r\n]*(?=\r?$)', re.M)


def upgrade_loader_lines(text, script):
    """Rewrite outdated loader lines; returns (text, number changed)."""
    current = LOADER.replace("SCRIPT", script)
    changed = 0

    def repl(m):
        nonlocal changed
        if m.group(0) != current:
            changed += 1
        return current

    return LOADER_LINE_RE.sub(repl, text), changed


def loader_lines(script, args, eol):
    return LOADER.replace("SCRIPT", script) + eol + f"await run(dv, {{ {args} }});"


def layout_args(hub, folder, script):
    if (hub, folder, script) == (DEFAULT_HUB, DEFAULT_FOLDER, DEFAULT_SCRIPT):
        return ""
    return f', hub: "{hub}", folder: "{folder}", script: "{script}"'


def create_block(script, type_name, eol, hub=DEFAULT_HUB, folder=DEFAULT_FOLDER):
    args = f'action: "create", type: "{type_name}"' + layout_args(hub, folder, script)
    return "```dataviewjs" + eol + loader_lines(script, args, eol) + eol + "```"


def finish_block(script, eol):
    return "```dataviewjs" + eol + loader_lines(script, 'action: "finish"', eol) + eol + "```"


def upgrade_v2_calls(text, script, hub, folder):
    """Replace v2.0 dv.view() buttons with the loader; returns (text, count)."""
    eol = eol_of(text)

    def repl(m):
        args = re.sub(r', (?:hub|folder|view): "[^"]*"', "", m.group("args"))
        if args.startswith('action: "create"'):
            args += layout_args(hub, folder, script)
        return loader_lines(script, args, eol)

    return V2_CALL_RE.subn(repl, text)


def eol_of(text):
    return "\r\n" if "\r\n" in text else "\n"


def frontmatter(text):
    m = FRONTMATTER_RE.match(text)
    return m.group("body") if m else None


def has_key(fm, key):
    return fm is not None and re.search(rf"^{re.escape(key)}:", fm, re.M) is not None


def repair_double_write(text, fm):
    """Undo v1 double-write damage; returns (text, frontmatter body)."""
    if has_key(fm, "done"):
        return text, fm
    m = DOUBLE_WRITE_RE.search(text)
    if not m:
        return text, fm
    eol = eol_of(text)
    fm_match = FRONTMATTER_RE.match(text)
    if not fm_match or m.start() < fm_match.end():
        return text, fm
    new_fm = fm.rstrip("\r\n") + eol + "done:" + eol + m.group("done").rstrip("\r\n")
    new = "---" + eol + new_fm + eol + "---" + eol + text[m.end():]
    return new, new_fm


class Migration:
    def __init__(self, vault, hub, folder, script, dry_run):
        self.vault = vault
        self.hub = hub
        self.folder = folder
        self.script = script
        self.dry_run = dry_run
        self.backup_dir = vault / f".workout-migration-backup-{datetime.now():%Y%m%d-%H%M%S}"
        self.changes = []

    # -- file helpers -------------------------------------------------------

    def rel(self, path):
        return path.relative_to(self.vault).as_posix()

    def read(self, path):
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()

    def backup(self, path):
        dest = self.backup_dir / self.rel(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)

    def write(self, path, text, what):
        self.changes.append(f"modify  {self.rel(path)}: {what}")
        if self.dry_run:
            return
        if path.exists():
            self.backup(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def remove(self, path, what):
        self.changes.append(f"remove  {self.rel(path)}: {what}")
        if self.dry_run:
            return
        self.backup(path)
        path.unlink()

    def md_files(self):
        for p in sorted(self.vault.rglob("*.md")):
            parts = p.relative_to(self.vault).parts
            if any(part.startswith(".") for part in parts):
                continue  # .obsidian, .trash, earlier backups
            yield p

    # -- steps --------------------------------------------------------------

    def install_script(self):
        dest = self.vault / self.script
        new = self.read(REPO_SCRIPT)
        if dest.exists() and self.read(dest) == new:
            return
        what = "update tracker script" if dest.exists() else "install tracker script"
        self.changes.append(f"{'modify ' if dest.exists() else 'create '} {self.rel(dest)}: {what}")
        if self.dry_run:
            return
        if dest.exists():
            self.backup(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_SCRIPT, dest)

    def migrate_hub(self):
        path = self.vault / self.hub
        if not path.exists():
            print(f"warning: hub note {self.hub} not found; skipping hub migration "
                  f"(use --hub if it lives elsewhere)", file=sys.stderr)
            return
        text = self.read(path)
        eol = eol_of(text)
        types = []

        def repl(m):
            types.append(m.group("type").strip())
            return create_block(self.script, types[-1], eol, self.hub, self.folder)

        new = CREATE_BUTTON_RE.sub(repl, text)
        what = [f"v1 Create buttons -> DataviewJS ({', '.join(types)})"] if types else []
        new, n = upgrade_v2_calls(new, self.script, self.hub, self.folder)
        if n:
            what.append(f"{n} v2.0 button(s) -> workout.md loader")
        new, n = upgrade_loader_lines(new, self.script)
        if n:
            what.append(f"updated {n} button loader(s)")
        if new != text:
            self.write(path, new, "; ".join(what))

    def migrate_workouts(self):
        folder = self.vault / self.folder
        if not folder.is_dir():
            print(f"warning: workout folder {self.folder} not found; skipping notes "
                  f"(use --folder if it lives elsewhere)", file=sys.stderr)
            return
        for path in sorted(folder.rglob("*.md")):
            text = self.read(path)
            fm = frontmatter(text)
            if not has_key(fm, "plan"):
                continue  # not a v1/v2 workout note
            eol = eol_of(text)
            new = text
            what = []

            new, fm = repair_double_write(new, fm)
            if new != text:
                what.append("repaired v1 double-write (done: moved to frontmatter, duplicate body removed)")

            new, n = FINISH_BUTTON_RE.subn(lambda _m: finish_block(self.script, eol), new)
            if n:
                what.append("v1 Finish button -> DataviewJS")

            new, n = upgrade_v2_calls(new, self.script, self.hub, self.folder)
            if n:
                what.append("v2.0 Finish button -> workout.md loader")

            new, n = upgrade_loader_lines(new, self.script)
            if n:
                what.append("updated Finish button loader")

            new, n = FINISH_TAG_RE.subn(">", new)
            if n:
                what.append("removed Templater finish tag")

            if not has_key(fm, "done") and "action: \"finish\"" not in new:
                m = NOTES_CALLOUT_RE.search(new)
                block = "---" + eol + finish_block(self.script, eol) + eol + eol
                if m:
                    new = new[:m.start()] + block + new[m.start():]
                else:
                    new = new.rstrip("\r\n") + eol + eol + block
                what.append("added Finish button (workout not finished yet)")

            if new != text:
                self.write(path, new, "; ".join(what))

    def remove_old_files(self):
        for path in self.md_files():
            if SHIM_RE.match(self.read(path)):
                self.remove(path, "v1 Templater shim template")
        for name, (marker, what) in OLD_SCRIPTS.items():
            for path in sorted(self.vault.rglob(name)):
                if any(part.startswith(".") for part in path.relative_to(self.vault).parts):
                    continue
                if marker in self.read(path):
                    self.remove(path, what)

    def fix_stray_done(self):
        folder = (self.vault / self.folder).resolve()
        for path in self.md_files():
            if folder in path.resolve().parents:
                continue
            text = self.read(path)
            m = FRONTMATTER_RE.match(text)
            if not m or has_key(m.group("body"), "plan"):
                continue
            body = m.group("body")
            new_body = re.sub(r"^done:[ \t]*\{\}[ \t]*(?:\r?\n|\Z)", "", body, flags=re.M)
            if new_body == body:
                continue
            eol = eol_of(text)
            rest = text[m.end():]
            new_body = new_body.rstrip("\r\n")
            new = (f"---{eol}{new_body}{eol}---{eol}" if new_body else "") + rest
            self.write(path, new, "removed stray empty 'done: {}' frontmatter")

    def run(self):
        self.install_script()
        self.migrate_hub()
        self.migrate_workouts()
        self.remove_old_files()
        self.fix_stray_done()


def main():
    ap = argparse.ArgumentParser(
        description="Upgrade a vault to the current workout tracker (from v1 Buttons/Templater or v2.0 workout.js).")
    ap.add_argument("vault", type=Path, help="path to the Obsidian vault folder")
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="show what would change without touching any file")
    ap.add_argument("--hub", default=DEFAULT_HUB,
                    help="hub note path inside the vault (default: %(default)s)")
    ap.add_argument("--folder", default=DEFAULT_FOLDER,
                    help="workout notes folder inside the vault (default: %(default)s)")
    ap.add_argument("--script", default=DEFAULT_SCRIPT,
                    help="where to install the tracker script note (default: %(default)s)")
    args = ap.parse_args()

    vault = args.vault.expanduser().resolve()
    if not (vault / ".obsidian").is_dir():
        sys.exit(f"error: {vault} does not look like an Obsidian vault (no .obsidian folder)")
    if not REPO_SCRIPT.exists():
        sys.exit(f"error: {REPO_SCRIPT} not found; run this script from a full copy of the repository")

    mig = Migration(vault, args.hub, args.folder, args.script, args.dry_run)
    mig.run()

    if not mig.changes:
        print("Nothing to do: the vault is already migrated.")
        return
    for line in mig.changes:
        print(line)
    print()
    if args.dry_run:
        print(f"Dry run: {len(mig.changes)} change(s) would be made. Run again without --dry-run to apply.")
    else:
        print(f"Applied {len(mig.changes)} change(s). Originals backed up to {mig.backup_dir}")
        print("Next: in Obsidian, make sure Dataview's 'Enable JavaScript Queries' is on. "
              "Buttons (and Templater, if nothing else uses it) can be uninstalled.")


if __name__ == "__main__":
    main()
