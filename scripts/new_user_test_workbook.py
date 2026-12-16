"""Build specs/UserTestScripts.xlsx from every specs/features/*/user-tests.json (step 5 of the feature loop).

    python3 scripts/new_user_test_workbook.py            # needs openpyxl (pip install openpyxl; the bench env has it)
    python3 scripts/new_user_test_workbook.py --check    # exit 1 if the workbook is out of date (for CI / pre-commit)

One sheet "All scripts" (one row per script, with Result / Tested by / Date / Notes columns for testers) and one
sheet per feature. Never edit the workbook by hand: change the JSON and run this again.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / "specs" / "features"
OUT = ROOT / "specs" / "UserTestScripts.xlsx"
REQUIRED = ("id", "title", "who", "where", "prepare", "steps", "expected")
HEADERS = [
	"Feature",
	"#",
	"Scenario",
	"Who (role)",
	"Where",
	"Prepare",
	"Steps",
	"Expected result",
	"Covers",
	"Result",
	"Tested by",
	"Date",
	"Notes",
]
WIDTHS = [22, 5, 34, 20, 34, 34, 60, 42, 16, 12, 16, 12, 30]


def load():
	"""[(feature, title, [script, ...])] sorted by folder; errors stop the run with the file and the problem."""
	out, errors = [], []
	for path in sorted(FEATURES.glob("*/user-tests.json")):
		if path.parent.name.startswith("_"):
			continue
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except ValueError as e:
			errors.append(f"{path.relative_to(ROOT)}: not valid JSON ({e})")
			continue
		scripts = data.get("scripts") or []
		if not scripts:
			errors.append(f"{path.relative_to(ROOT)}: no scripts")
		for s in scripts:
			missing = [k for k in REQUIRED if not s.get(k)]
			if missing:
				errors.append(
					f"{path.relative_to(ROOT)} script {s.get('id', '?')}: missing {', '.join(missing)}"
				)
		out.append((data.get("feature") or path.parent.name, data.get("title") or path.parent.name, scripts))
	if errors:
		sys.exit("user-tests.json problems:\n  " + "\n  ".join(errors))
	return out


def rows(features):
	for feature, _title, scripts in features:
		for s in scripts:
			steps = "\n".join(f"{i}. {step}" for i, step in enumerate(s["steps"], 1))
			yield [
				feature,
				str(s["id"]),
				s["title"],
				s["who"],
				s["where"],
				s["prepare"],
				steps,
				s["expected"],
				", ".join(s.get("covers") or []),
				"",
				"",
				"",
				"",
			]


def fingerprint(features):
	return hashlib.sha256(json.dumps(features, sort_keys=True).encode()).hexdigest()[:16]


def build(features):
	from openpyxl import Workbook
	from openpyxl.styles import Alignment, Font, PatternFill
	from openpyxl.worksheet.datavalidation import DataValidation

	wb = Workbook()
	head_fill, head_font = PatternFill("solid", fgColor="1B3A6B"), Font(bold=True, color="FFFFFF")
	wrap = Alignment(wrap_text=True, vertical="top")

	def sheet(ws, data):
		ws.append(HEADERS)
		for cell in ws[1]:
			cell.fill, cell.font, cell.alignment = head_fill, head_font, wrap
		for r in data:
			ws.append(r)
		for i, w in enumerate(WIDTHS, 1):
			ws.column_dimensions[ws.cell(1, i).column_letter].width = w
		for row in ws.iter_rows(min_row=2):
			for cell in row:
				cell.alignment = wrap
		ws.freeze_panes = "C2"
		ws.auto_filter.ref = ws.dimensions
		result = DataValidation(type="list", formula1='"Pass,Fail,Blocked,Not run"', allow_blank=True)
		ws.add_data_validation(result)
		result.add(f"J2:J{max(ws.max_row, 2)}")

	ws = wb.active
	ws.title = "All scripts"
	sheet(ws, list(rows(features)))
	for feature, _title, scripts in features:
		sheet(wb.create_sheet(feature[:31]), list(rows([(feature, _title, scripts)])))
	about = wb.create_sheet("About")
	about.append(
		[
			"Generated from specs/features/*/user-tests.json by scripts/new_user_test_workbook.py. Do not edit by hand."
		]
	)
	about.append(["Source fingerprint", fingerprint(features)])
	wb.save(OUT)


def current_fingerprint():
	if not OUT.exists():
		return None
	from openpyxl import load_workbook

	ws = load_workbook(OUT, read_only=True)["About"]
	for row in ws.iter_rows(values_only=True):
		if row and row[0] == "Source fingerprint":
			return row[1]
	return None


if __name__ == "__main__":
	features = load()
	if "--check" in sys.argv[1:]:
		if current_fingerprint() != fingerprint(features):
			sys.exit(
				"specs/UserTestScripts.xlsx is out of date: run python3 scripts/new_user_test_workbook.py"
			)
		print("UserTestScripts.xlsx is up to date")
		sys.exit(0)
	build(features)
	total = sum(len(s) for _f, _t, s in features)
	print(f"wrote {OUT.relative_to(ROOT)}: {total} script(s) from {len(features)} feature(s)")
