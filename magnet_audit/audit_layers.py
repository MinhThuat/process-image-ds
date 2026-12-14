"""Read-only audit of real PSD text, comparing current renderer to pre-Arch commit a74fe81."""
import copy, gc, hashlib, importlib.util, json, shutil, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from psd_tools import PSDImage
ROOT=Path.cwd(); OUT=ROOT/'studio/magnet_audit'
sys.path.insert(0,str(ROOT/'studio')); import magnet as current
spec=importlib.util.spec_from_file_location('before_arch',OUT/'magnet_before_arch.py')
before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
# Background detection is not part of this per-layer geometry audit.
# Production analyze still extracts all fields; saving real templates is a separate check.
current._bg_layer=before._bg_layer=lambda psd:(None,None)

def metrics(original,rendered):
 a=np.asarray(original.getchannel('A'))>127;b=np.asarray(rendered.getchannel('A'))>127
 def box(m):
  ys,xs=np.where(m)
  return [int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)] if len(xs) else None
 return {'iou':round(float((a&b).sum()/max(1,(a|b).sum())),4),'source_bbox':box(a),'render_bbox':box(b)}

def plain_render(module,f,tdir,canvas,roi):
 im=Image.new('RGBA',canvas)
 f=copy.deepcopy(f); f['effects']={};f['pattern']=False
 module._draw_field(im,f,tdir,f['text'])
 return im.crop(roi)

selected=set(sys.argv[1:])
all_results=[r for r in json.loads((OUT/'layer-results.json').read_text()) if r['case'] not in selected] if selected and (OUT/'layer-results.json').exists() else []
for info in json.loads((OUT/'inventory.json').read_text()):
 path=ROOT/info['path'];case=path.stem
 if selected and case not in selected:continue
 dest=OUT/case;dest.mkdir(exist_ok=True)
 t0=time.monotonic();psd=PSDImage.open(path);canvas=psd.size
 print('START',case,flush=True)
 result={'case':case,'path':info['path'],'canvas':list(canvas),'fields':[],'code_version':'d643138'}
 try:
  ca=current.analyze(path);ba=before.analyze(path)
  cf={f['layer']:f for f in ca['fields']};bf={f['layer']:f for f in ba['fields']}
  (dest/'fields-current.json').write_text(json.dumps(ca['fields'],ensure_ascii=False,indent=2))
  (dest/'fields-before.json').write_text(json.dumps(ba['fields'],ensure_ascii=False,indent=2))
  for i,l in enumerate(current._type_layers(psd)):
   f=cf[l.name];old=bf[l.name]
   font=current._resolve_font(f['font_name'],path.parent)
   entry={'layer':l.name,'text':l.text,'warp':(f.get('text_geometry') or {}).get('warp'),
          'arc_before':old['arc'],'arc_current':f['arc'],'size_before':old['size_px'],'size_current':f['size_px'],
          'effects_unsupported':f['effects'].get('_unsupported',[]),'pattern':f.get('pattern'),
          'font':str(font) if font else None}
   if not font:
    entry['error']='Missing font';result['fields'].append(entry);continue
   tdir=dest/'field-fonts';(tdir/'fonts').mkdir(parents=True,exist_ok=True)
   shutil.copy2(font,tdir/'fonts'/font.name)
   x0,y0,x1,y1=l.bbox;px=max(200,(x1-x0)//3);py=max(200,(y1-y0)//2)
   roi=(max(0,x0-px),max(0,y0-py),min(canvas[0],x1+px),min(canvas[1],y1+py))
   raw=Image.new('RGBA',(roi[2]-roi[0],roi[3]-roi[1]));raw.paste(l.topil().convert('RGBA'),(x0-roi[0],y0-roi[1]))
   new=plain_render(current,f,tdir,canvas,roi);prev=plain_render(before,old,tdir,canvas,roi)
   entry['current']=metrics(raw,new);entry['before']=metrics(raw,prev)
   entry['render_identical_to_before']=new.tobytes()==prev.tobytes()
   entry['geometry_delta']=round(entry['current']['iou']-entry['before']['iou'],4)
   panels=[]
   for title,im in [('PSD saved glyph',raw),('Before Arch fix',prev),('Current',new)]:
    # Show glyph silhouette alone: effects/pattern are excluded from this metric.
    alpha=im.getchannel('A');display=Image.new('RGBA',im.size,(20,40,65,0));display.putalpha(alpha)
    display.thumbnail((620,350));panel=Image.new('RGB',(640,390),'#eee5d8')
    panel.paste(display,((640-display.width)//2,35),display)
    ImageDraw.Draw(panel).text((12,10),title,fill='black');panels.append(panel)
   sheet=Image.new('RGB',(1920,390),'white')
   for j,panel in enumerate(panels):sheet.paste(panel,(640*j,0))
   name=f'layer-{i+1}.jpg';sheet.save(dest/name,quality=92);entry['comparison']=f'{case}/{name}'
   result['fields'].append(entry)
   print(case,repr(l.name),'arc',old['arc'],'->',f['arc'],'IoU',entry['before']['iou'],'->',entry['current']['iou'], 'SAME' if entry['render_identical_to_before'] else 'CHANGED',flush=True)
   del raw,new,prev
 except Exception as e:
  import traceback
  result['error']=str(e);traceback.print_exc()
 result['seconds']=round(time.monotonic()-t0,2)
 (dest/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
 all_results.append(result);(OUT/'layer-results.json').write_text(json.dumps(all_results,ensure_ascii=False,indent=2))
 del psd;gc.collect()
print('COMPLETE',len(all_results),'cases',flush=True)
regressions=[(r['case'],f['layer'],f['geometry_delta']) for r in all_results for f in r['fields'] if f.get('geometry_delta',0)<-.03]
print('REGRESSIONS',regressions,flush=True)
if regressions:sys.exit(1)
