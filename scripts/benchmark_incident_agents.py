from pathlib import Path
import os,time,json
from concurrent.futures import ThreadPoolExecutor

for line in Path('.env').read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep and key in {'DEEPSEEK_API_KEY','DEEPSEEK_API_KEYS','DEEPSEEK_BASE_URL','DEEPSEEK_MODEL','DEEPSEEK_VISION_MODEL','GEMINI_VISION_MODEL','GEMINI_API_KEY','GEMINI_API_KEYS','GOOGLE_API_KEY','NIVARAN_PLANNER_MODEL','NIVARAN_JUDGE_MODEL'}:
        os.environ.setdefault(key,value.strip().strip('"').strip("'"))
from io import BytesIO
from PIL import Image, ImageDraw
from agents.planner.service import plan
from agents.judge.service import judge
cases=[
 ('planner','single repair','open_department_work_order',{'members':[{'scrubbed_summary':'Broken light pole at the marked crossing; electrician needs to replace the lamp.'}],'department_ids':['D003']}),
 ('planner','compound repair','open_joint_work_order',{'members':[{'scrubbed_summary':'Water main leak damaged the road. Water supply must stop the leak before roads can restore the lane.'}],'department_ids':['D001','D002']}),
 ('planner','unclear jurisdiction','handoff_to_human',{'members':[{'scrubbed_summary':'Something bad near somewhere, no known location or service.'}],'department_ids':[]}),
 ('judge','documented correction','PASS',{'checklist':[{'id':'check','requirement':'Record the authorized directory update and matching read-back identifier','evidence_kind':'DOCUMENTED'}],'completion_note':'Authorized change DI-15 updated the directory from 100 to 200. Read-back DI-15 returned 200.'}),
 ('judge','ambiguous note','REVISION_REQUESTED',{'checklist':[{'id':'check','requirement':'Record authorized directory update and read-back identifier','evidence_kind':'DOCUMENTED'}],'completion_note':'We think this was completed but have no record.'}),
 ('judge','contradictory note','REVISION_REQUESTED',{'checklist':[{'id':'check','requirement':'Read back the corrected code 200','evidence_kind':'DOCUMENTED'}],'completion_note':'I attempted to update the code to 200, but read-back still showed 100.'}),
]
def panel(open_hole):
    image=Image.new("RGB",(460,300),"#666b70")
    draw=ImageDraw.Draw(image)
    draw.rectangle((20,20,100,55),fill="#ddddbb")
    draw.ellipse((175,90,340,236),fill="#171717" if open_hole else "#a6a6a6")
    out=BytesIO()
    image.save(out,"JPEG",quality=85)
    return out.getvalue()
vision={"checklist":[{"id":"cover","requirement":"The dark open hole is covered in the After image","evidence_kind":"VISUAL"}],
        "completion_note":"Worker submitted a repaired-site photo.","image_labels":["Before","After"]}
from agents.vision import backend
if backend():
    cases.extend([("judge","visual covered hole","PASS",vision),("judge","visual hole still open","REVISION_REQUESTED",vision)])
def run(case):
    stage,name,expected,context=case
    t=time.perf_counter()
    try:
        if stage=='planner':
            result,usage=plan(context)
        else:
            images=(panel(True),panel(name.endswith('still open'))) if name.startswith('visual') else ()
            result,usage=judge(context,images=images)
        actual=next(call.tool for call in result.tool_calls if call.tool!='flag_chronic_recurrence') if stage=='planner' else result.verdict
        return dict(stage=stage,name=name,expected=expected,actual=actual,**vars(usage),seconds=round(time.perf_counter()-t,3))
    except Exception as error:
        response=getattr(error,'response',None)
        reason=None
        if hasattr(error,'errors'): reason=[(item['loc'],item['type']) for item in error.errors()]
        if response is not None:
            reason=response.json().get('error',{}).get('message','')[:800]
        return dict(stage=stage,name=name,expected=expected,error=type(error).__name__,status=response.status_code if response is not None else None,reason=reason)
with ThreadPoolExecutor(max_workers=3) as pool:
    print(json.dumps(list(pool.map(run,cases)),indent=2))
