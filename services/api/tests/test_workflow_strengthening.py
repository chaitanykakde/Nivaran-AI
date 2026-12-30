"""Task ownership and conservative evidence handling preserve independent work."""
from io import BytesIO
from datetime import datetime,timezone
from uuid import uuid4
from pathlib import Path
import importlib.util

import pytest
from PIL import Image, ImageDraw

from test_escalation import lab, case, state
from test_policy_runtime import runtime
from services.tools import task_ownership
from agents.judge.evidence import visual_findings


def orders(db):
    gid,_=case(db)
    row=db.execute('SELECT incident_id FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    iid=row['incident_id']
    db.execute("UPDATE incidents SET status='WAITING_ON_DEPT',routing_lane='HUMAN_QUEUE' WHERE incident_id=%s",(iid,))
    source=db.execute("""INSERT INTO incident_work_orders(incident_id,work_round,department_id,instructions,status,due_at)
                        VALUES (%s,1,'D001','Repair the school entrance road','IN_PROGRESS',now()+interval '1 day') RETURNING *""",(iid,)).fetchone()
    other=db.execute("""INSERT INTO incident_work_orders(incident_id,work_round,department_id,instructions,status,due_at)
                        VALUES (%s,1,'D003','Clear the separate waste task','VERIFIED_PASS',now()+interval '1 day') RETURNING *""",(iid,)).fetchone()
    parent=db.execute('SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE',(iid,)).fetchone()
    return gid,parent,source,other


def test_unchanged_task_loop_stops_at_senior_and_keeps_independent_completed_work(lab,monkeypatch):
    monkeypatch.setenv('NIVARAN_WORKFLOW_REVIEW','1')
    with lab() as db:
        gid,parent,source,other=orders(db)
        first=task_ownership.move(db,parent,source,'D002','The water team must inspect this same task')
        moved=first['order']
        assert moved['task_key']==source['task_key']
        assert task_ownership.move(db,parent,source,'D002','Retry of same request')['already_moved']
        blocked=task_ownership.move(db,parent,moved,'D001','Send the unchanged task back to Roads')
        assert blocked['blocked']
        assert state(db,gid)['level']=='SENIOR'
        assert db.execute('SELECT status FROM incident_work_orders WHERE id=%s',(other['id'],)).fetchone()['status']=='VERIFIED_PASS'
        assert db.execute('SELECT work_round FROM incidents WHERE incident_id=%s',(parent['incident_id'],)).fetchone()['work_round']==1


def test_recorded_progress_allows_return_without_unchanged_loop(lab,monkeypatch):
    monkeypatch.setenv('NIVARAN_WORKFLOW_REVIEW','1')
    with lab() as db:
        gid,parent,source,other=orders(db)
        moved=task_ownership.move(db,parent,source,'D002','Inspect the pipe beneath the road')['order']
        db.execute("UPDATE incident_work_orders SET interim_relief_note='Isolated the leak and documented the pipe inspection' WHERE id=%s",(moved['id'],))
        changed=db.execute('SELECT * FROM incident_work_orders WHERE id=%s FOR UPDATE',(moved['id'],)).fetchone()
        assert changed['progress_revision']==1
        returned=task_ownership.move(db,parent,changed,'D001','Pipe inspection complete; road work can continue')
        assert not returned['blocked']
        assert returned['order']['task_key']==source['task_key']


def image_bytes(image):
    out=BytesIO();image.save(out,'PNG');return out.getvalue()


def photo():
    image=Image.new('RGB',(400,300),'white');draw=ImageDraw.Draw(image)
    for n in range(35):
        x=n*11;y=(n*37)%240
        draw.rectangle((x,y,x+30,y+50),fill=(n*7%255,n*19%255,n*31%255))
    return image


def test_resized_and_cropped_photos_get_uncertainty_finding_not_fraud_claim():
    image=photo();before=image_bytes(image)
    assert visual_findings(before,image_bytes(image.resize((200,150))))==('POSSIBLE_RESIZE_OR_CROP',)
    assert visual_findings(before,image_bytes(image.crop((80,60,320,240))))==('POSSIBLE_RESIZE_OR_CROP',)
    assert visual_findings(before,image_bytes(Image.new('RGB',(200,150),'gray')))==('PHOTO_UNCLEAR',)


def test_current_task_view_excludes_replaced_orders(lab,monkeypatch):
    from domain.incident_desk import work_orders
    monkeypatch.setenv('NIVARAN_WORKFLOW_REVIEW','1')
    with lab() as db:
        gid,parent,source,other=orders(db)
        moved=task_ownership.move(db,parent,source,'D002','The water team owns this repair')['order']
        current=work_orders(db,parent['incident_id'],1)
        assert {row['id'] for row in current}=={moved['id'],other['id']}


def test_planner_receives_active_local_department_instead_of_master_default(lab):
    from services.tools.agent_policy_context import effective_catalog
    with lab() as db:
        rows=effective_catalog(db,[{'category_id':'C001','secondary_category_ids':[],
                                   'submitted_at':datetime.now(timezone.utc),'location':{'taluka':'Degloor'},'responsible_department_id':'D021'}])
        assert [row['department_id'] for row in rows]==['D001']
        assert rows[0]['policy_version']=='V4'
        no_override=effective_catalog(db,[{'category_id':'C001','submitted_at':datetime.now(timezone.utc),'location':{'taluka':'Nanded'}}])
        assert [row['department_id'] for row in no_override]==['D021']


def test_intake_prompt_and_fresh_tools_use_the_active_version_and_local_override(lab):
    import json
    from domain.goal_agent import GoalIntakeAgent
    from domain.intake_tools import IntakeToolbox
    from domain.records import DraftRecord
    from domain.repository import InMemoryRepository
    with lab() as db:
        repo=InMemoryRepository()
        agent=GoalIntakeAgent(repo)
        toolbox=agent._new_toolbox()
        draft=DraftRecord(draft_id=str(uuid4()),channel='WEB',idempotency_key=str(uuid4()),
                          category_id='C001',broad_location_taluka='Degloor',created_at=datetime.now(timezone.utc))
        prompt=agent._prompt(draft,'A pothole on this road',toolbox)
        state=json.loads(prompt.split('\nSTATE:\n',1)[1])
        assert state['active_policy_version']=='V4'
        assert state['active_category_count']==60
        assert state['effective_policy']['department_id']=='D001'
        assert toolbox.catalog.get('C060')
        assert 'the 30 civic categories' not in prompt


def test_full_migration_replay_preserves_reassigned_tasks(lab,monkeypatch):
    monkeypatch.setenv('NIVARAN_WORKFLOW_REVIEW','1')
    with lab() as db:
        gid,parent,source,other=orders(db)
        moved=task_ownership.move(db,parent,source,'D002','The water team needs to inspect this same task')['order']
        root=Path(__file__).resolve().parents[3]
        for path in sorted((root/'packages/seed-data/sql').glob('*.sql')):
            if not path.name.startswith('99-'):db.execute(path.read_text())
        from domain.incident_desk import work_orders
        assert {row['id'] for row in work_orders(db,parent['incident_id'],1)}=={moved['id'],other['id']}
        assert db.execute('SELECT superseded_by FROM incident_work_orders WHERE id=%s',(source['id'],)).fetchone()['superseded_by']==moved['id']


def test_extend_joint_keeps_existing_order_ids_and_verified_work(lab, monkeypatch):
    from domain import incident_desk
    from guards.officer_auth import OfficerPrincipal

    monkeypatch.setenv("NIVARAN_AGENT_WORKFLOW", "1")
    reviewer = OfficerPrincipal("test-addressal", "test", "RESOLVING_OFFICER", None, None, False)
    with lab() as db:
        _, parent, road, waste = orders(db)
        result = incident_desk.add_orders(
            db, parent, reviewer, ["D002"], "Inspect the water service.", False, extend_joint=True,
        )
        by_dept = {work["department_id"]: work for work in result}
        assert by_dept["D001"]["id"] == road["id"]
        assert by_dept["D001"]["status"] == "IN_PROGRESS"
        assert by_dept["D003"]["id"] == waste["id"]
        assert by_dept["D003"]["status"] == "VERIFIED_PASS"
        assert by_dept["D002"]["status"] == "ASSIGNED"
        assert len({work["joint_work_order_id"] for work in result}) == 1
        assert all(work["joint_work_order_id"] for work in result)
        retried = incident_desk.add_orders(
            db, parent, reviewer, ["D002"], "Inspect the water service.", False, extend_joint=True,
        )
        assert {work["id"] for work in result} == {work["id"] for work in retried}


def test_joint_baseline_applies_only_to_the_matching_team(lab):
    from services.tools.proof_policy import proof_context, requires_proof

    with lab() as db:
        gid, parent, road, _ = orders(db)
        iid = parent["incident_id"]
        road = {**road, "joint_work_order_id": uuid4()}
        water = {**road, "department_id": "D002"}
        db.execute("""UPDATE grievances SET responsible_department_id='D001',
            ext_metadata=jsonb_set(ext_metadata,'{policy_decision,department_id}',to_jsonb('D001'::text))
            WHERE grievance_id=%s""", (gid,))
        assert not requires_proof(proof_context(db, iid, road))
        assert not requires_proof(proof_context(db, iid, water))
        db.execute("""INSERT INTO grievance_attachments(id,grievance_id,storage_key,mime_type,size_bytes,kind)
                      VALUES (gen_random_uuid(),%s,'test/road.png','image/png',10,'citizen')""",(gid,))
        assert requires_proof(proof_context(db, iid, road))
        assert not requires_proof(proof_context(db, iid, water))
        db.execute("UPDATE grievances SET disputed_at=now() WHERE grievance_id=%s", (gid,))
        assert requires_proof(proof_context(db, iid, water))
