import importlib.util,json,sys,time
from pathlib import Path
out=Path('studio/magnet_audit');sys.path.insert(0,'studio');import magnet
spec=importlib.util.spec_from_file_location('before',out/'magnet_before_arch.py');before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
path=Path('magnet_tooltool/LTL142607A18/LTL142607A18-01.psd');case=out/path.stem
results=[]
for label,module,fields_name,pick in [('before-all',before,'fields-before.json',None),('current-name-only',magnet,'fields-current.json','Steph')]:
 fields=json.loads((case/fields_name).read_text());fields=[f for f in fields if not pick or f['layer']==pick]
 t=time.monotonic();print('START',label,flush=True)
 try:
  module.save_template(path,label,fields,case/'diagnostic-data')
  result={'scenario':label,'status':'saved'}
 except Exception as e:result={'scenario':label,'status':'error','error':str(e)}
 result['seconds']=round(time.monotonic()-t,2);results.append(result);print(result,flush=True)
 (out/'ltl-save-comparison.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
