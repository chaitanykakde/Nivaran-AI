"""Independent raw-CSV/SQLite oracle for offline policy checks, not runtime code.

No evaluator, snapshot-normalization or shared answer-validation helpers imported.
SQL joins, SQL calendar arithmetic and SQLite JSON types provide a separate check.
"""
import csv
import sqlite3


class PolicyCaseReference:
    def __init__(self, folder, as_of):
        self.version = folder.name
        self.as_of = as_of.isoformat()
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.create_function("nonblank", 1, lambda value: isinstance(value, str) and bool(value.strip()))
        self.db.executescript("""
            CREATE TABLE departments(id TEXT PRIMARY KEY,name TEXT,webhook TEXT);
            CREATE TABLE categories(id TEXT PRIMARY KEY,department TEXT,sla INTEGER,sensitive INTEGER,
                hidden INTEGER,auto INTEGER,assignee TEXT,evidence TEXT,hours TEXT);
            CREATE TABLE local_rules(category TEXT,taluka TEXT,department TEXT,sla INTEGER,review INTEGER,
                PRIMARY KEY(category,taluka));
            CREATE TABLE fields(id TEXT PRIMARY KEY,type TEXT,low INTEGER,high INTEGER);
            CREATE TABLE choices(field TEXT,choice TEXT);
            CREATE TABLE requirements(category TEXT,field TEXT,position INTEGER);
        """)
        def rows(name):
            with (folder / name).open(encoding="utf-8-sig", newline="") as stream:
                return list(csv.DictReader(stream))
        for row in rows("department_directory.csv"):
            self.db.execute("INSERT INTO departments VALUES (?,?,?)", (row["department_id"], row["department_name"], row["mock_webhook_id"]))
        for row in rows("grievance_category_master.csv"):
            self.db.execute("INSERT INTO categories VALUES (?,?,?,?,?,?,?,?,?)", (
                row["category_id"], row["responsible_department_id"], int(row["sla_days"]),
                row["sensitive"] == "True", row["identity_hiding"] == "True", row["auto_resolution_allowed"] == "True",
                row["default_assignee"], row.get("evidence_mode", "original"), row.get("escalation_hours", "24|12")))
            for position, field in enumerate(filter(None, row["required_fields"].split("|"))):
                self.db.execute("INSERT INTO requirements VALUES (?,?,?)", (row["category_id"], field, position))
        for row in rows("local_rules.csv"):
            self.db.execute("INSERT INTO local_rules VALUES (?,?,?,?,?)", (
                row["category_id"], row["taluka"], row["department_id"], int(row["sla_days"]), row["require_review"] == "True"))
        for row in rows("fields.csv"):
            low, high = (map(int, row["constraint"].split("..")) if row["type"] == "integer" else (None, None))
            self.db.execute("INSERT INTO fields VALUES (?,?,?,?)", (row["field_id"], row["type"], low, high))
            if row["type"] == "enum":
                self.db.executemany("INSERT INTO choices VALUES (?,?)", [(row["field_id"], option) for option in row["constraint"].split("|")])

    def close(self):
        self.db.close()

    def expected(self, row):
        effective = self.db.execute("""
            WITH policy AS (
                SELECT c.*,COALESCE(l.department,c.department) AS chosen_department,
                    COALESCE(l.sla,c.sla) AS chosen_sla,COALESCE(l.review,0) AS local_review,
                    l.category IS NOT NULL AS matched
                FROM categories c LEFT JOIN local_rules l ON l.category=c.id AND l.taluka=:taluka
                WHERE c.id=:category
            )
            SELECT p.*,d.name,d.webhook,date(:submitted, '+' || p.chosen_sla || ' days') AS due,
                p.sensitive OR p.hidden OR NOT p.auto OR p.local_review
                  OR p.chosen_department='D020' OR p.id IN ('C010','C017','C018','C026','C030') AS review,
                CASE WHEN p.matched THEN d.name || ' - Duty Officer (Demo)' ELSE p.assignee END AS chosen_assignee
            FROM policy p JOIN departments d ON d.id=p.chosen_department
        """, {"taluka": row["taluka"], "category": row["category_id"], "submitted": row["submitted_on"]}).fetchone()
        if effective is None or effective["due"] is None:
            raise ValueError("invalid_reference_input")
        errors = self.db.execute("""
            WITH answers AS (
                SELECT f.*,r.position,json_type(:answers,'$.' || f.id) AS kind,
                    json_extract(:answers,'$.' || f.id) AS answer
                FROM requirements r JOIN fields f ON f.id=r.field WHERE r.category=:category
            ), checked AS (
                SELECT id,position,CASE
                    WHEN kind IS NULL THEN 'missing'
                    WHEN type='text' AND kind='text' AND nonblank(answer) THEN NULL
                    WHEN type='boolean' AND kind IN ('true','false') THEN NULL
                    WHEN type='integer' AND kind IN ('integer','real')
                         AND answer=CAST(answer AS INTEGER) AND answer BETWEEN low AND high THEN NULL
                    WHEN type='enum' AND kind='text'
                         AND EXISTS(SELECT 1 FROM choices c WHERE c.field=answers.id AND c.choice=answers.answer) THEN NULL
                    ELSE 'invalid' END AS code
                FROM answers
            ) SELECT id,code FROM checked WHERE code IS NOT NULL ORDER BY position
        """, {"answers": row["answers_json"], "category": row["category_id"]}).fetchall()
        required = [item[0] for item in self.db.execute(
            "SELECT field FROM requirements WHERE category=? ORDER BY position", (row["category_id"],))]
        return {
            "policy_version": self.version,
            "department_id": effective["chosen_department"], "department_name": effective["name"],
            "mock_webhook_id": effective["webhook"], "default_assignee": effective["chosen_assignee"],
            "sla_days": effective["chosen_sla"], "due_date": effective["due"],
            "requires_review": bool(effective["review"]), "mask_identity": bool(effective["sensitive"] or effective["hidden"]),
            "sensitive": bool(effective["sensitive"]), "identity_hiding": bool(effective["hidden"]),
            "auto_resolution_allowed": bool(effective["auto"]), "matched_local_rule": bool(effective["matched"]),
            "required_fields": required, "submitted_on": row["submitted_on"], "sla_due_at": None,
            "privacy_mode": "MASKED_RELAY" if effective["sensitive"] or effective["hidden"] else "ANONYMOUS",
            "routing_lane": "HUMAN_QUEUE" if effective["review"] else "AI_LANE", "closure_authorized": False,
            "overdue": effective["due"] < self.as_of,
            "evidence_mode": effective["evidence"], "escalation_hours": [int(value) for value in effective["hours"].split("|")],
            "field_errors": [{"field_id": item["id"], "code": item["code"]} for item in errors],
            "missing_fields": [item["id"] for item in errors if item["code"] == "missing"],
            "invalid_fields": [item["id"] for item in errors if item["code"] == "invalid"], "answers_complete": not errors,
        }
