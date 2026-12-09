#!/usr/bin/env python3
"""Migrate an Obsidian vault from the v1 workout tracker (Buttons + Templater)
to v2 (DataviewJS buttons via Fitness/Scripts/workout.js).

Usage:
    python3 migrate.py /path/to/vault --dry-run   # show what would change
    python3 migrate.py /path/to/vault             # apply the changes

What it does:
  1. Installs Fitness/Scripts/workout.js from this repository into the vault.
  2. Hub note: replaces each Buttons "Create Workout" block with a DataviewJS button.
  3. Workout notes: replaces the Buttons "Finish Workout" block with the DataviewJS
     finish button, removes leftover Templater finish tags, and adds a finish
     button to unfinished notes that have none.
  4. Removes the v1 Templater files (the "Create * Workout" shim templates and
     createWorkout.js / finishWorkout.js), identified by their contents.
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
REPO_VIEW = REPO_DIR / "Fitness" / "Scripts" / "workout.js"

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
V1_SCRIPTS = {
    "createWorkout.js": "module.exports = createWorkout",
    "finishWorkout.js": "module.exports = finishWorkout",
}


DEFAULT_HUB = "Fitness/Workouts.md"
DEFAULT_FOLDER = "Fitness/Workouts"
DEFAULT_VIEW = "Fitness/Scripts/workout"


def create_block(view, type_name, eol, hub=DEFAULT_HUB, folder=DEFAULT_FOLDER):
    extra = ""
    if (hub, folder, view) != (DEFAULT_HUB, DEFAULT_FOLDER, DEFAULT_VIEW):
        extra = f', hub: "{hub}", folder: "{folder}", view: "{view}"'
    return eol.join([
        "```dataviewjs",
        f'await dv.view("{view}", {{ action: "create", type: "{type_name}"{extra} }})',
        "```",
    ])


def finish_block(view, eol):
    return eol.join([
        "```dataviewjs",
        f'await dv.view("{view}", {{ action: "finish" }})',
        "```",
    ])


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
    def __init__(self, vault, hub, folder, view, dry_run):
        self.vault = vault
        self.hub = hub
        self.folder = folder
        self.view = view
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

    def install_view(self):
        dest = self.vault / (self.view + ".js")
        new = self.read(REPO_VIEW)
        if dest.exists() and self.read(dest) == new:
            return
        what = "update workout.js" if dest.exists() else "install workout.js"
        self.changes.append(f"{'modify ' if dest.exists() else 'create '} {self.rel(dest)}: {what}")
        if self.dry_run:
            return
        if dest.exists():
            self.backup(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_VIEW, dest)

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
            return create_block(self.view, types[-1], eol, self.hub, self.folder)

        new = CREATE_BUTTON_RE.sub(repl, text)
        if new != text:
            self.write(path, new, f"Create buttons -> DataviewJS ({', '.join(types)})")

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

            new, n = FINISH_BUTTON_RE.subn(lambda _m: finish_block(self.view, eol), new)
            if n:
                what.append("Finish button -> DataviewJS")

            new, n = FINISH_TAG_RE.subn(">", new)
            if n:
                what.append("removed Templater finish tag")

            if not has_key(fm, "done") and "action: \"finish\"" not in new:
                m = NOTES_CALLOUT_RE.search(new)
                block = "---" + eol + finish_block(self.view, eol) + eol + eol
                if m:
                    new = new[:m.start()] + block + new[m.start():]
                else:
                    new = new.rstrip("\r\n") + eol + eol + block
                what.append("added Finish button (workout not finished yet)")

            if new != text:
                self.write(path, new, "; ".join(what))

    def remove_v1_files(self):
        for path in self.md_files():
            if SHIM_RE.match(self.read(path)):
                self.remove(path, "v1 Templater shim template")
        for name, marker in V1_SCRIPTS.items():
            for path in sorted(self.vault.rglob(name)):
                if any(part.startswith(".") for part in path.relative_to(self.vault).parts):
                    continue
                if marker in self.read(path):
                    self.remove(path, "v1 Templater user script")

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
        self.install_view()
        self.migrate_hub()
        self.migrate_workouts()
        self.remove_v1_files()
        self.fix_stray_done()


def main():
    ap = argparse.ArgumentParser(
        description="Migrate a vault from the Buttons/Templater workout tracker (v1) to v2.")
    ap.add_argument("vault", type=Path, help="path to the Obsidian vault folder")
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="show what would change without touching any file")
    ap.add_argument("--hub", default=DEFAULT_HUB,
                    help="hub note path inside the vault (default: %(default)s)")
    ap.add_argument("--folder", default=DEFAULT_FOLDER,
                    help="workout notes folder inside the vault (default: %(default)s)")
    ap.add_argument("--view", default=DEFAULT_VIEW,
                    help="where to install workout.js, without .js (default: %(default)s)")
    args = ap.parse_args()

    vault = args.vault.expanduser().resolve()
    if not (vault / ".obsidian").is_dir():
        sys.exit(f"error: {vault} does not look like an Obsidian vault (no .obsidian folder)")
    if not REPO_VIEW.exists():
        sys.exit(f"error: {REPO_VIEW} not found; run this script from a full copy of the repository")

    mig = Migration(vault, args.hub, args.folder, args.view, args.dry_run)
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
