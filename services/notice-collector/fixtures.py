"""Synthetic notices for offline local demos. These are never official guidance."""
from datetime import date, timedelta
from pathlib import Path

from store import Document

FIXTURE_ID = "nanded-offline"


def seed_fixture_source(db):
    db.execute("""INSERT INTO department_notice_sources
        (source_id,issuer,allowed_hosts,department_ids,enabled,auto_publish,allow_auto_resolution,source_kind)
        VALUES (%s,'Synthetic Nanded notice fixtures',ARRAY['nwcmc.gov.in','nanded.gov.in','mahafood.gov.in'],
                ARRAY['D002','D012','D015'],true,true,true,'FIXTURE') ON CONFLICT DO NOTHING""",(FIXTURE_ID,))


def fixture_documents(day: date):
    end = day + timedelta(days=2)
    fixtures = [
        ("rationing","https://nwcmc.gov.in/","NWCMC three-day water rationing","SCHEDULE_ROUTINE",
         "D002","C004",["T015"],"Mock rationing schedule. The training notice lists the morning water distribution window.",
         ["Check the announced morning distribution window."],True),
        ("rto-warning","https://nanded.gov.in/en/notice_category/announcements/","Nanded RTO e-Challan APK fraud alert",
         "FRAUD_ALERT","D012","C021",["ALL"],"Mock advisory about unsolicited e-Challan APK links.",
         ["Use the official transport portal to check a challan."],False),
        ("ration-ekyc","https://mahafood.gov.in/","Ration e-KYC rule","POLICY_CHANGE",
         "D015","C025",["ALL"],"Mock notice explaining the published process for ration e-KYC.",
         ["Check the current procedure on the official Food and Civil Supplies portal."],True),
        ("tender","https://nwcmc.gov.in/","Contractor tender","SCHEDULE_ROUTINE","D002","C004",
         ["T015"],"Internal procurement notice.",[],False),
    ]
    for key,url,title,kind,dept,category,scope,note,steps,eligible in fixtures:
        summary = dict(is_citizen_relevant=key!="tender",notice_type=kind,department_ids=[dept],
                       category_ids=[category],taluka_scope=scope,title=title,summary_en=note,citizen_next_steps=steps,
                       effective_from=day.isoformat(),valid_until=end.isoformat(),auto_resolve_eligible=eligible,
                       confidence=.99)
        body = f"<article><h1>{title}</h1><p>Synthetic local fixture {day} – {end}. {note}</p></article>"
        yield Document(key,url,body.encode(),"text/html",title), summary
    scan = Path(__file__).with_name("samples").joinpath("scanned-water-circular.pdf").read_bytes()
    yield Document("scanned",None,scan,"application/pdf","Scanned Marathi/Hindi circular"), None
