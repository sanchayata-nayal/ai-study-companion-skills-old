#!/usr/bin/env python3
"""Build upload-ready study project folders from an evidence-reviewed JSON plan.

Semantic syllabus analysis belongs to the accompanying skill. This program
enforces packaging, source integrity, capacity reservations, and safe refresh.
It uses only the Python standard library and makes no network/API calls.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

MAX_FILES = 25
INSTRUCTION_LIMIT = 8000  # strict: 8000 itself is rejected
STATE_FILE = ".builder-manifest.json"
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class PlanError(ValueError):
    """A plan or existing output cannot be packaged safely."""


def within(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def component(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise PlanError(f"{field} must be a nonempty folder/file name")
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', value) or value[-1] in " ." or value.split(".")[0].upper() in RESERVED:
        raise PlanError(f"Unsafe {field}: {value!r}")
    return value


def relative_path(value: object, field: str, allow_glob: bool = False) -> Path:
    if not isinstance(value, str) or not value:
        raise PlanError(f"{field} must be a nonempty relative path")
    cleaned = value.replace("\\", "/")
    p = Path(cleaned)
    if p.is_absolute() or re.match(r"^[A-Za-z]:", cleaned) or ".." in p.parts or cleaned.startswith("/"):
        raise PlanError(f"Traversal or absolute path is not allowed for {field}: {value}")
    if not allow_glob and any(c in cleaned for c in "*?["):
        raise PlanError(f"Wildcards are not allowed for {field}: {value}")
    return p


def digest(path: Path, cache: dict | None = None) -> str:
    stat = path.stat()
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    if cache is not None and key in cache:
        return cache[key]
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    result = h.hexdigest()
    if cache is not None:
        cache[key] = result
    return result


def encoded(text: str) -> bytes:
    return (text.rstrip() + "\n").encode("utf-8")


def cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def load_plan(path: Path) -> dict:
    try:
        plan = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanError(f"Cannot read plan {path}: {exc}") from exc
    if not isinstance(plan, dict):
        raise PlanError("The plan must be a JSON object")
    return plan


def preflight(plan: dict, output_override: Path | None = None) -> dict:
    """Validate the complete plan without creating or changing any output."""
    for key in ("subject_root", "output_root", "subject", "projects"):
        if key not in plan:
            raise PlanError(f"Missing plan field: {key}")
    subject_root = Path(plan["subject_root"]).expanduser()
    output = output_override or Path(plan["output_root"]).expanduser()
    if not subject_root.is_absolute() or not output.is_absolute():
        raise PlanError("subject_root and output_root must be absolute")
    subject_root, output = subject_root.resolve(), output.resolve()
    if not subject_root.is_dir():
        raise PlanError(f"Subject root does not exist: {subject_root}")
    if output == subject_root or within(subject_root, output):
        raise PlanError("Output cannot be the subject root or its ancestor")
    if not isinstance(plan["projects"], list) or not plan["projects"]:
        raise PlanError("projects must be a nonempty list")
    generated, prepared, source_paths = {}, [], set()
    used_ids, used_folders, cache = set(), set(), {}
    policy = plan.get("source_policy")
    slide_delivery = plan.get("slide_delivery")
    chat_slides = slide_delivery is not None
    if chat_slides:
        if not isinstance(slide_delivery, dict) or slide_delivery.get("mode") != "chat_upload_per_lecture" or slide_delivery.get("teaching_gate") != "require_uploaded_lecture":
            raise PlanError("slide_delivery requires chat_upload_per_lecture mode and require_uploaded_lecture teaching gate")
        if not isinstance(slide_delivery.get("basis"), str) or not slide_delivery["basis"].strip():
            raise PlanError("slide_delivery requires the learner's explicit authorization basis")
        if not isinstance(policy, dict) or "handout" not in policy.get("required_source_kinds", []) or "lecture_slides" in policy.get("required_source_kinds", []):
            raise PlanError("Chat-upload setup requires a handout and explicitly defers the lecture_slides requirement")
    allowed_kinds, required_kinds, excluded_roots, excluded_hashes = set(), set(), [], set()
    if policy is not None:
        if not isinstance(policy, dict):
            raise PlanError("source_policy must be an object")
        for key in ("allowed_source_kinds", "required_source_kinds", "excluded_directories"):
            values = policy.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
                raise PlanError(f"source_policy.{key} must be a list of nonempty strings")
        allowed_kinds = set(policy.get("allowed_source_kinds", []))
        required_kinds = set(policy.get("required_source_kinds", []))
        if not required_kinds <= allowed_kinds:
            raise PlanError("Required source kinds must also be allowed source kinds")
        reject_hashes = policy.get("reject_excluded_content_hashes", False)
        if not isinstance(reject_hashes, bool):
            raise PlanError("reject_excluded_content_hashes must be true or false")
        if not isinstance(policy.get("reject_unexpected_readings", False), bool):
            raise PlanError("reject_unexpected_readings must be true or false")
        for value in policy.get("excluded_directories", []):
            excluded = (subject_root / relative_path(value, "excluded directory")).resolve()
            if not within(excluded, subject_root):
                raise PlanError(f"Excluded directory escapes subject root: {value}")
            excluded_roots.append(excluded)
            if reject_hashes and excluded.is_dir():
                for candidate in excluded.rglob("*"):
                    if candidate.is_file():
                        resolved = candidate.resolve()
                        if not within(resolved, subject_root):
                            raise PlanError(f"Excluded source escapes subject root: {candidate}")
                        excluded_hashes.add(digest(resolved, cache))

    def emit(rel: Path, data: bytes | dict) -> None:
        key = rel.as_posix()
        if key.casefold() in {k.casefold() for k in generated}:
            raise PlanError(f"Generated destination collision: {key}")
        generated[key] = data

    for spec in plan["projects"]:
        if not isinstance(spec, dict):
            raise PlanError("Each project must be an object")
        pid = component(spec.get("id"), "project id")
        name = component(spec.get("name"), "project name")
        folder = component(f"{pid} - {name}", "project folder")
        if pid.casefold() in used_ids or folder.casefold() in used_folders:
            raise PlanError(f"Duplicate project id/folder: {pid}")
        used_ids.add(pid.casefold()); used_folders.add(folder.casefold())
        instructions = spec.get("instructions")
        if not isinstance(instructions, str) or not instructions.strip():
            raise PlanError(f"{pid}: instructions must be nonempty text")
        chars = len(instructions)
        utf16 = len(instructions.encode("utf-16-le")) // 2
        if max(chars, utf16) >= INSTRUCTION_LIMIT:
            raise PlanError(f"{pid}: instructions contain {chars} characters / {utf16} UTF-16 units; must be <8000")
        for text_key in ("starting_prompt", "study_context"):
            if not isinstance(spec.get(text_key), str) or not spec[text_key].strip():
                raise PlanError(f"{pid}: {text_key} must be nonempty text")
        for text_key in ("continuation_prompt", "handoff_template"):
            if text_key in spec and (not isinstance(spec[text_key], str) or not spec[text_key].strip()):
                raise PlanError(f"{pid}: {text_key} must be nonempty text when supplied")
        pending_slides = spec.get("pending_slides", [])
        if pending_slides and not chat_slides:
            raise PlanError(f"{pid}: pending_slides requires an explicit slide_delivery declaration")
        if chat_slides and (not isinstance(pending_slides, list) or not pending_slides):
            raise PlanError(f"{pid}: chat-upload setup requires pending_slides reservations")
        slide_sessions = set()
        for pending_slide in pending_slides:
            if not isinstance(pending_slide, dict):
                raise PlanError(f"{pid}: pending_slides entries must be objects")
            session, count = pending_slide.get("session"), pending_slide.get("expected_count")
            if not isinstance(session, int) or isinstance(session, bool) or session < 1 or session in slide_sessions:
                raise PlanError(f"{pid}: pending slide sessions must be unique positive integers")
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                raise PlanError(f"{pid}: pending slide expected_count must be a positive integer")
            slide_sessions.add(session)
        reserved_slides = sum(s["expected_count"] for s in pending_slides)
        upload, duplicates, names, hashes = [], [], {}, {}

        def add_file(path: Path, role: str, reason: str, origin: str, kind: str = "") -> None:
            path = path.resolve()
            if not path.is_file():
                raise PlanError(f"{pid}: required source file is missing: {path}")
            if within(path, output):
                raise PlanError(f"{pid}: sources cannot come from output: {path}")
            if path.parent != subject_root and within(output, path.parent):
                raise PlanError(f"Output cannot be inside a source directory: {path.parent}")
            if any(within(path, excluded) for excluded in excluded_roots):
                raise PlanError(f"{pid}: attachment is inside an excluded source directory: {path}")
            filename = component(path.name, "upload filename")
            sha = digest(path, cache)
            if sha in excluded_hashes:
                raise PlanError(f"{pid}: attachment matches excluded source content, even if renamed: {path}")
            if filename.casefold() in names and names[filename.casefold()] != sha:
                raise PlanError(f"{pid}: different files share upload basename {filename}")
            if sha in hashes:
                duplicates.append({"source": str(path), "kept": hashes[sha], "reason": "Identical file content; no duplicate upload slot used"})
                return
            if filename.casefold() == "study context.md":
                raise PlanError(f"{pid}: source collides with generated Study Context.md")
            names[filename.casefold()] = sha; hashes[sha] = filename
            record = {"filename": filename, "source": str(path), "role": role, "kind": kind, "reason": reason, "origin": origin, "sha256": sha, "bytes": path.stat().st_size}
            upload.append(record); source_paths.add(path)

        for src in spec.get("sources", []):
            kind = src.get("kind", "")
            if policy is not None and (not isinstance(kind, str) or kind not in allowed_kinds):
                raise PlanError(f"{pid}: explicit source kind is not allowed: {kind!r}")
            rel = relative_path(src["path"], "source path")
            path = (subject_root / rel).resolve()
            if not within(path, subject_root):
                raise PlanError(f"Source escapes subject root: {rel}")
            add_file(path, src.get("role", "source"), src.get("reason", ""), "source", kind)
        present_kinds = {item["kind"] for item in upload if item["origin"] == "source"}
        if required_kinds - present_kinds:
            raise PlanError(f"{pid}: required source kinds are missing: {', '.join(sorted(required_kinds - present_kinds))}")
        pending = []
        seen_readings = set()
        for reading in spec.get("pending_readings", []):
            rel = relative_path(reading["glob"], "reading glob", allow_glob=True)
            exact = reading.get("expected_files")
            if exact is not None:
                if not isinstance(exact, list):
                    raise PlanError(f"{pid}: expected_files must be a list of exact basenames")
                exact = [component(value, "expected reading filename") for value in exact]
                if len({value.casefold() for value in exact}) != len(exact):
                    raise PlanError(f"{pid}: expected reading filenames must be unique")
            expected = reading.get("expected_count", len(exact) if exact is not None else 0)
            if not isinstance(expected, int) or isinstance(expected, bool) or expected < 0:
                raise PlanError(f"{pid}: reading expected_count must be a nonnegative integer")
            if exact is not None and expected < len(exact):
                raise PlanError(f"{pid}: expected_count cannot be smaller than expected_files")
            matches = sorted(p for p in subject_root.glob(rel.as_posix()) if p.is_file())
            for path in matches:
                resolved = path.resolve()
                if not within(resolved, subject_root):
                    raise PlanError(f"Reading escapes subject root: {path}")
                if resolved in seen_readings:
                    raise PlanError(f"{pid}: overlapping reading patterns match {path}")
                seen_readings.add(resolved)
                add_file(path, "lecture reading", reading.get("reason", ""), "reading", "lecture_reading")
            details = {**reading, "expected_count": expected, "matched_files": [str(p) for p in matches], "matched_count": len(matches)}
            if exact is None:
                details["reserved_slots"] = max(0, expected - len(matches))
            else:
                matched_names = {path.name.casefold() for path in matches}
                expected_names = {value.casefold() for value in exact}
                missing = [name for name in exact if name.casefold() not in matched_names]
                details.update(expected_files=exact, missing_expected_files=missing,
                               unexpected_reading_files=[str(path) for path in matches if path.name.casefold() not in expected_names],
                               reserved_slots=len(missing) + max(0, expected - len(exact)))
                if policy and policy.get("reject_unexpected_readings") and details["unexpected_reading_files"]:
                    raise PlanError(f"{pid}: unexpected reading files require content review and a plan update: {', '.join(details['unexpected_reading_files'])}")
            pending.append(details)
        for src in spec.get("audit_files", []):
            value = src["path"]
            path = Path(value)
            if not path.is_absolute():
                path = subject_root / relative_path(value, "audit path")
            add_file(path, "audit/reference", src.get("reason", ""), "audit", "audit_reference")
        context_data = encoded(spec["study_context"])
        context = {"filename": "Study Context.md", "source": "generated from reviewed project plan", "role": "study context", "kind": "study_context", "reason": "Scope, learner context and evidence boundaries for the companion", "origin": "generated", "sha256": hashlib.sha256(context_data).hexdigest(), "bytes": len(context_data)}
        upload.append(context)
        actual = len(upload)
        reserved = sum(item["reserved_slots"] for item in pending)
        projected = actual + reserved + reserved_slides
        if actual > MAX_FILES or projected > MAX_FILES:
            raise PlanError(f"{pid}: {actual} ready + {reserved} reading slots + {reserved_slides} slide slots = {projected} projected upload files; limit is 25. Regroup or remove a justified source; nothing was written.")
        summary = {"id": pid, "name": name, "folder": folder, "scope": spec.get("scope", []), "sessions": spec.get("sessions", []), "purpose": spec.get("purpose", ""), "phase": spec.get("phase", ""), "estimated_hours": spec.get("estimated_hours", {}), "file_count": actual, "reserved_reading_slots": reserved, "projected_file_count": projected, "free_slots_after_readings": MAX_FILES - projected, "instruction_characters": chars, "instruction_utf16_units": utf16, "files": upload, "pending_readings": pending, "deduplicated_files": duplicates, "exclusions": spec.get("exclusions", [])}
        if chat_slides:
            summary.update(readiness="SETUP_ONLY_AWAITING_LECTURE_SLIDES", reserved_slide_slots=reserved_slides, pending_slides=pending_slides, slide_delivery=slide_delivery)
        if policy is not None:
            summary["source_policy"] = policy
        prepared.append(summary)
        base = Path(folder)
        for record in upload:
            emit(base / "Upload files" / record["filename"], context_data if record["origin"] == "generated" else record)
        emit(base / "Project Instructions.txt", instructions.encode("utf-8"))
        emit(base / "Starting Prompt.txt", encoded(spec["starting_prompt"]))
        if "continuation_prompt" in spec:
            emit(base / "Continue Prompt.txt", encoded(spec["continuation_prompt"]))
        if "handoff_template" in spec:
            emit(base / "Session Handoff Template.md", encoded(spec["handoff_template"]))
        emit(base / "manifest.json", encoded(json.dumps(summary, ensure_ascii=False, indent=2)))
        emit(base / "File Allocation.md", encoded(allocation(summary)))
        progress_rel = base / "Study Progress.md"
        existing_progress = output / progress_rel
        emit(progress_rel, existing_progress.read_bytes() if existing_progress.is_file() else encoded("# Study progress\n\nCompletion has not been assessed. Update this file after each session.\n\n| Date | Topic | Evidence of understanding | Mistake or gap | Next action |\n|---|---|---|---|---|\n"))

    report = {"valid": True, "subject": plan["subject"], "subject_root": str(subject_root), "output_root": str(output), "limits": {"max_upload_files": MAX_FILES, "instructions_must_be_less_than": INSTRUCTION_LIMIT}, "learner_context": plan.get("learner_context", {}), "project_count": len(prepared), "projects": prepared}
    if chat_slides:
        report.update(readiness="SETUP_ONLY_AWAITING_LECTURE_SLIDES", slide_delivery=slide_delivery)
    if policy is not None:
        report["source_policy"] = policy
    emit(Path("validation_report.json"), encoded(json.dumps(report, ensure_ascii=False, indent=2)))
    emit(Path("README.md"), encoded(readme(report)))
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["Project ID", "Project", "Upload filename", "Role", "Kind", "Reason", "Source", "SHA256"])
    for item in prepared:
        for f in item["files"]:
            writer.writerow([item["id"], item["name"], f["filename"], f["role"], f["kind"], f["reason"], f["source"], f["sha256"]])
    emit(Path("upload_manifest.csv"), b"\xef\xbb\xbf" + stream.getvalue().encode("utf-8"))
    # Existing output is validated last, but still before any mutation.
    old_state_path = output / STATE_FILE
    if output.exists() and not output.is_dir():
        raise PlanError(f"Output is not a directory: {output}")
    old = {}
    if old_state_path.exists():
        try:
            old = json.loads(old_state_path.read_text(encoding="utf-8"))["managed_files"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise PlanError(f"Cannot read managed output state: {old_state_path}") from exc
        for key, sha in old.items():
            rel = relative_path(key, "managed state path")
            path = output / rel
            if path.is_symlink() or (path.exists() and not within(path.resolve(), output)):
                raise PlanError(f"Managed path escapes output: {path}")
            if path.exists() and path.name != "Study Progress.md" and digest(path, cache) != sha:
                raise PlanError(f"Managed file has local edits; preserve or resolve it before refresh: {path}")
    old_folded = {key.casefold() for key in old}
    for key in generated:
        path = output / key
        # An existing progress log is explicitly user owned and preserved.
        if path.exists() and key.casefold() not in old_folded and path.name != "Study Progress.md":
            raise PlanError(f"Refusing to overwrite an unrelated file: {path}")
        for parent in path.parents:
            if parent == output.parent:
                break
            if parent.is_symlink():
                raise PlanError(f"Output path contains a symlink: {parent}")
            if parent.exists() and not parent.is_dir():
                raise PlanError(f"Output directory collides with a file: {parent}")
    return {"output": output, "generated": generated, "old": old, "report": report}


def allocation(project: dict) -> str:
    lines = [f"# {project['id']} {project['name']}", "", project["purpose"], "", f"Scope: {'; '.join(project['scope'])}", "", f"Phase: {project['phase']}", "", f"Upload {project['file_count']} ready files. Reserve {project['reserved_reading_slots']} reading slots. Projected total: {project['projected_file_count']}/25. Headroom after planned readings: {project['free_slots_after_readings']}.", "", f"Project Instructions.txt: {project['instruction_characters']} characters, {project['instruction_utf16_units']} UTF-16 units. Paste its content into Project Instructions; do not upload it. Paste Starting Prompt.txt as the first message.", "", "## Exact files to upload", "", "Upload only the files in `Upload files`. Setup files outside that folder do not consume upload slots.", "", "| File | Role | Why it belongs |", "|---|---|---|"]
    if project.get("pending_slides"):
        lines[2:2] = ["SETUP ONLY: lecture slides are absent/unreviewed. Ask for the selected lecture PPT/PDF in chat and inspect it before teaching. Handout groupings are provisional, not a completed slide audit.", "", f"Additionally reserve {project['reserved_slide_slots']} slide file slots; these are already included in the projected total. Exact deck names/counts require review on arrival.", "", "| Pending handout session | Reserved slide files |", "|---|---:|", *[f"| {s['session']} | {s['expected_count']} |" for s in project['pending_slides']], ""]
    lines += [f"| {cell(f['filename'])} | {cell(f['role'])} | {cell(f['reason'])} |" for f in project["files"]]
    lines += ["", "## Readings to add when available", "", "| Session | Matching source path | Expected | Ready | Reserved |", "|---|---|---|---|---|"]
    lines += [f"| {p.get('session', '')} | {cell(p['glob'])} | {p['expected_count']} | {p['matched_count']} | {p['reserved_slots']} |" for p in project["pending_readings"]]
    for reading in project["pending_readings"]:
        if "expected_files" in reading:
            missing = {name.casefold() for name in reading["missing_expected_files"]}
            lines += ["", f"### Exact readings for session {reading.get('session', '')}", "", "| Expected filename | Status |", "|---|---|"]
            lines += [f"| {cell(name)} | {'MISSING - slot reserved' if name.casefold() in missing else 'READY'} |" for name in reading["expected_files"]]
            if reading["unexpected_reading_files"]:
                lines += ["", "Unexpected matching reading files are included in the upload count but do not satisfy named missing readings. Review their suitability:"]
                lines += [f"- {value}" for value in reading["unexpected_reading_files"]]
    if not project["pending_readings"]:
        lines.append("No pending readings are configured for this project.")
    lines += ["", "## Deliberately excluded", ""]
    lines += [f"- EXCLUDE {x.get('file_or_group', '')} — {x.get('reason', '')}" for x in project["exclusions"]] or ["No exclusions were supplied by the reviewed plan."]
    if project["deduplicated_files"]:
        lines += ["", "## Identical content included once", ""]
        lines += [f"- {x['source']} → {x['kept']}. {x['reason']}" for x in project["deduplicated_files"]]
    return "\n".join(lines)


def readme(report: dict) -> str:
    lines = [f"# {report['subject']} study companion projects", "", "These are local preparation folders. Create the corresponding ChatGPT projects, paste each Project Instructions.txt into its instructions, upload only its Upload files contents, then paste Starting Prompt.txt into a new chat. No ChatGPT projects have been created automatically.", "", "The 25-file cap and strict <8000-character instruction cap are the user's packaging constraints. Each project reserves capacity for its planned readings.", "", "## Project outlook", "", "| Project | Phase | First-pass hours estimate | Ready files | Reserved readings | Projected files | Instruction characters / UTF-16 |", "|---|---|---|---|---|---|---|"]
    if report.get("slide_delivery"):
        lines[2:2] = ["SETUP ONLY: awaiting lecture slides. Handout-based groups are provisional. Attach the selected lecture PPT/PDF in chat; inspect every visible slide before teaching. No slide coverage has been established. Projected totals below include both future readings and the slide reservations listed in each File Allocation.md.", ""]
    for p in report["projects"]:
        hours = p["estimated_hours"]
        estimate = f"{hours.get('min', '?')}-{hours.get('max', '?')}" if hours else "Not yet estimated"
        lines.append(f"| {p['id']} {cell(p['name'])} | {cell(p['phase'])} | {estimate} | {p['file_count']} | {p['reserved_reading_slots']} | {p['projected_file_count']}/25 | {p['instruction_characters']} / {p['instruction_utf16_units']} |")
    lines += ["", "Estimates describe a guided first pass, not mastery. Implementation, debugging and revisits require reassessment. Keep the total study load within the learner's weekly budget.", "", "## Learner context as supplied", "", "```json", json.dumps(report["learner_context"], ensure_ascii=False, indent=2), "```", "", "## Refresh after readings arrive", "", "Add readings at the source paths listed in File Allocation.md, then rerun the same plan. Validation runs for all projects before any output is updated. If a future allocation would exceed 25 files, the generator stops and requests regrouping; it never silently drops evidence. Study Progress.md is preserved. Local edits to other managed outputs are protected and must be resolved before refreshing.", "", "Use validation_report.json for counts, pending readings and source hashes; upload_manifest.csv lists exact file allocations."]
    return "\n".join(lines)


def build(plan: dict, output_override: Path | None = None, validate_only: bool = False) -> dict:
    checked = preflight(plan, output_override)
    if validate_only:
        return checked["report"]
    output = checked["output"]
    # Every semantic and collision check above has completed before staging.
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".study-project-stage-", dir=output.parent))
    try:
        state = {}
        for rel, data in checked["generated"].items():
            path = stage / rel; path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, bytes):
                path.write_bytes(data)
            else:
                shutil.copy2(data["source"], path)
                if digest(path) != data["sha256"]:
                    raise PlanError(f"Source changed during staging; nothing updated: {data['source']}")
            state[rel] = digest(path)
        (stage / STATE_FILE).write_bytes(encoded(json.dumps({"schema_version": 1, "managed_files": state}, ensure_ascii=False, indent=2)))
        output.mkdir(parents=True, exist_ok=True)
        # Preserve unrelated files, and remove only obsolete builder-managed files.
        for rel in checked["old"]:
            if rel not in state:
                target = output / relative_path(rel, "obsolete managed path")
                if target.name != "Study Progress.md" and target.is_file():
                    target.unlink()
        for rel in [*checked["generated"], STATE_FILE]:
            target = output / rel; target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / rel, target)
    finally:
        shutil.rmtree(stage)
    return checked["report"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Reviewed project plan JSON")
    parser.add_argument("--validate-only", action="store_true", help="Check every project without writing files")
    parser.add_argument("--output", type=Path, help="Override output_root (absolute path)")
    args = parser.parse_args(argv)
    try:
        report = build(load_plan(args.plan), args.output, args.validate_only)
    except (PlanError, OSError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"{'Validated' if args.validate_only else 'Built'} {report['project_count']} projects for {report['subject']}")
    for p in report["projects"]:
        print(f"{p['id']}: {p['file_count']} ready + {p['reserved_reading_slots']} reading slots + {p.get('reserved_slide_slots', 0)} slide slots = {p['projected_file_count']}/25; instructions {p['instruction_characters']} chars / {p['instruction_utf16_units']} UTF-16 units")
    if not args.validate_only:
        print(report["output_root"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
