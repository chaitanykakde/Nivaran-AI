"""Explicit provisioning; never invoked by policy activation or intake."""
from secrets import token_urlsafe
from nivaran_db.passwords import hash_password
from services.tools.escalation import owners, LEVELS


def provision(db, department_id):
    if not db.execute('SELECT 1 FROM department_directory WHERE department_id=%s',(department_id,)).fetchone():
        raise ValueError('Unknown department')
    owners(db)
    duty=db.execute("SELECT taluka_scope,can_view_sensitive FROM officer_accounts WHERE username=%s AND role='OFFICER' AND department_id=%s",
                    ('officer.'+department_id.lower(),department_id)).fetchone()
    issued=[]
    for level in LEVELS:
        username=('officer.' if level=='DUTY' else level.lower()+'.')+department_id.lower()
        row=db.execute('SELECT * FROM officer_accounts WHERE username=%s FOR UPDATE',(username,)).fetchone()
        if row and (row['role']!='OFFICER' or row['department_id']!=department_id or row['department_level']!=level or not row['is_active']):
            raise ValueError('Existing account does not match this department responsibility')
        if not row:
            password=token_urlsafe(24)
            row=db.execute("""INSERT INTO officer_accounts(username,password_hash,role,department_id,department_level,taluka_scope,can_view_sensitive)
                              VALUES (%s,%s,'OFFICER',%s,%s,%s,%s) RETURNING *""",
                           (username,hash_password(password),department_id,level,duty['taluka_scope'] if duty else None,duty['can_view_sensitive'] if duty else False)).fetchone()
            issued.append({'username':username,'password':password,'department_id':department_id,'department_level':level})
        # A stable owner key preserves previous event references and deadlines.
        db.execute('UPDATE escalation_owners SET user_id=%s,display_name=%s WHERE department_id=%s AND level=%s',
                   (row['user_id'],username,department_id,level))
    return issued
