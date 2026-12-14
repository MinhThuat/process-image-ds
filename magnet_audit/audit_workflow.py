"""Exercise save/load/render for every fixture; writes only to studio/magnet_audit."""
import gc,json,sys,time,traceback
from pathlib import Path
from PIL import Image,ImageDraw
import argparse,faulthandler
ap=argparse.ArgumentParser();ap.add_argument("--case");args=ap.parse_args()
faulthandler.dump_traceback_later(90,repeat=True)
ROOT=Path.cwd();OUT=ROOT/'studio/magnet_audit'
sys.path.insert(0,str(ROOT/'studio'));import magnet
rows=[]
for info in json.loads((OUT/'inventory.json').read_text()):
 path=ROOT/info['path'];case=path.stem;dest=OUT/case
 if args.case and case!=args.case:continue
 print('START workflow',case,flush=True);t=time.monotonic();r={'case':case}
 try:
  fields=json.loads((dest/'fields-current.json').read_text())
  valid=[f for f in fields if f['font_file']]
  r['skipped_fields']=[f['layer'] for f in fields if not f['font_file']]
  tpl=magnet.save_template(path,case,valid,dest/'data')
  loaded=magnet.load_template(case,dest/'data')
  assert loaded==tpl,'Template round trip changed data'
  values={f['key']:f['text'] for f in valid}
  changed={**values,valid[0]['key']:'Test Name'}
  paths=magnet.render_rows(case,[{'order':'original-text',**values},{'order':'changed-text',**changed}],dest/'data',dest/'renders',('png',))
  for p in paths:
   with Image.open(p) as im:assert list(im.size)==info['canvas']
  assert paths[0].read_bytes()!=paths[1].read_bytes(),'Replacement produced same image'
  from psd_tools import PSDImage
  psd=PSDImage.open(path)
  ref=path.with_suffix('.png')
  if ref.is_file():reference=Image.open(ref).convert('RGBA');r['reference']='provided PNG'
  else:
   reference=psd.topil()
   if reference is None:reference=psd.composite();r['reference']='psd-tools composite (no saved preview)'
   else:r['reference']='saved Photoshop preview'
  panels=[]
  for label,im in [('Original reference',reference),('Current: original text',Image.open(paths[0])),('Current: Test Name',Image.open(paths[1]))]:
   im=im.convert('RGBA');im.thumbnail((550,700));panel=Image.new('RGB',(570,740),'#dddddd')
   panel.paste(im,((570-im.width)//2,30),im);ImageDraw.Draw(panel).text((10,8),label,fill='black');panels.append(panel)
  sheet=Image.new('RGB',(1710,740),'white')
  for i,p in enumerate(panels):sheet.paste(p,(i*570,0))
  sheet.save(dest/'workflow.jpg',quality=92)
  r.update(status='completed',background=tpl.get('background'),comparison=f'{case}/workflow.jpg')
  print('PASS workflow',case,'background',bool(tpl.get('background')),flush=True)
 except Exception as e:
  r.update(status='error',error=str(e));traceback.print_exc()
 r['seconds']=round(time.monotonic()-t,2);rows.append(r)
 (OUT/(f'workflow-{args.case}.json' if args.case else 'workflow-results.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2));gc.collect()
print('WORKFLOW COMPLETE',len(rows),flush=True)
