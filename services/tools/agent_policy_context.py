"""Give the planner effective local departments, not category-master defaults."""
from nivaran_catalog import live_policy
from nivaran_catalog.policy_evaluator import EvaluationContext
from nivaran_catalog.talukas import TALUKA_NAMES


def effective_catalog(db,members):
    engine=live_policy.current(db)
    if engine is None:
        return None
    rows=[]
    seen=set()
    for member in members:
        taluka=(member.get('location') or {}).get('taluka') or member.get('broad_location_taluka')
        unmapped=taluka not in TALUKA_NAMES
        for category in [member['category_id'],*(member.get('secondary_category_ids') or [])]:
            outcome=engine.evaluate(category_id=category,taluka='UNMAPPED' if unmapped else taluka,
                                    submitted_on=member['submitted_at'],context=EvaluationContext(unmapped_location=unmapped))
            key=(category,outcome.department_id)
            if key in seen:continue
            seen.add(key)
            department=db.execute('SELECT department_name FROM department_directory WHERE department_id=%s',(outcome.department_id,)).fetchone()
            rows.append({'category_id':category,'category':category,'department_id':outcome.department_id,
                         'department_name':department['department_name'],'policy_version':engine.version})
    return rows
