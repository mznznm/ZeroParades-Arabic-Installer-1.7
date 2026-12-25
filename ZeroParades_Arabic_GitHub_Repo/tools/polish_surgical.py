# -*- coding: utf-8 -*-
"""Surgical literary polish pass on ZeroParades_Translation.xlsx (v7.3).
Targets unambiguous MT calques (في نهاية المطاف, من أجل أن, لقد تم/تمت, القيام بذلك/به/بها/بهذا, بواسطة الترام)
with strict tag-parity guard and formula-injection guard.
"""
import os
import re
import openpyxl

XLSX_PATH = r"D:\ZeroParades\ZeroParades_Arabic_Toolkit\ZeroParades_Translation.xlsx"
REPORT_PATH = r"D:\ZeroParades\Translation\surgical_polish_report.txt"

TAG_RE = re.compile(r"<[^>]+>|\{\d+\}")

RULES = [
    ("end_of_day", re.compile(r"في نهاية المطاف"), "في النهاية"),
    ("in_order_to", re.compile(r"من أجل أن\s+"), "لكي "),
    ("laqad_tamma", re.compile(r"(?:(?<=^)|(?<=[\s،.؟!:\"«(]))لقد\s+(تمّ|تمت|تم)(?=\s)"), r"\1"),
    ("qiyam_bithalik", re.compile(r"القيام بذلك\b"), "فعل ذلك"),
    ("qiyam_bihaza", re.compile(r"القيام بهذا\b"), "فعل هذا"),
    ("qiyam_bihi", re.compile(r"القيام به\b"), "فعله"),
    ("qiyam_biha", re.compile(r"القيام بها\b"), "فعلها"),
    ("biwasita_tram", re.compile(r"بواسطة الترام\b"), "بالترام"),
]


def tags_of(s):
    return sorted(TAG_RE.findall(s or ""))


def main():
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=False)
    ws = wb["Merged"]
    counts = {name: 0 for name, _, _ in RULES}
    changed_rows = 0
    skipped_tags = 0

    for row in ws.iter_rows(min_row=2):
        if len(row) <= 8:
            continue
        cell = row[8]
        val = cell.value
        if not isinstance(val, str) or not val.strip():
            continue
        new_val = val
        row_hits = []
        for name, pat, repl in RULES:
            updated, n = pat.subn(repl, new_val)
            if n > 0:
                new_val = updated
                counts[name] += n
                row_hits.append(name)

        if new_val != val:
            if tags_of(new_val) != tags_of(val):
                skipped_tags += 1
                continue
            cell.value = new_val
            if new_val.startswith("="):
                cell.data_type = "s"
            changed_rows += 1

    tmp_path = XLSX_PATH + ".tmp.xlsx"
    wb.save(tmp_path)
    os.replace(tmp_path, XLSX_PATH)

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(f"Surgical Polish Report\n")
        f.write(f"changed_rows={changed_rows}\n")
        f.write(f"skipped_tags={skipped_tags}\n")
        for k, v in counts.items():
            f.write(f"{k}={v}\n")

    print(f"DONE: changed_rows={changed_rows}, skipped_tags={skipped_tags}")
    for k, v in counts.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
