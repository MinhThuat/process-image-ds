import concurrent.futures,json,subprocess,sys,time
from pathlib import Path
out=Path('studio/magnet_audit');rows=json.loads((out/'inventory.json').read_text())
cases=[Path(r['path']).stem for r in rows if not (out/f"workflow-{Path(r['path']).stem}.json").exists()]
def run(case):
 (out/case).mkdir(exist_ok=True);log=out/case/'workflow.log';t=time.monotonic()
 with log.open('w') as f:
  try:
   p=subprocess.run([sys.executable,'-u',str(out/'audit_workflow.py'),'--case',case],stdout=f,stderr=subprocess.STDOUT,timeout=200)
   status=p.returncode
  except subprocess.TimeoutExpired:status='timeout 200s'
 result=out/f'workflow-{case}.json'
 if not result.exists():result.write_text(json.dumps([{'case':case,'status':'incomplete','error':str(status),'seconds':round(time.monotonic()-t)}]))
 print(case,'exit',status,'seconds',round(time.monotonic()-t),flush=True)
# Large effect fixtures get a separate sequential pass to avoid competing for RAM.
large=[c for c in cases if c in ['EFFECT','EFFECT_PNG','LNG152406A51']]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(run,[c for c in cases if c not in large]))
for case in large:run(case)
combined=[]
for p in sorted(out.glob('workflow-*.json')):combined.extend(json.loads(p.read_text()))
(out/'workflow-results.json').write_text(json.dumps(combined,ensure_ascii=False,indent=2))
print('ALL WORKFLOWS FINISHED',flush=True)
