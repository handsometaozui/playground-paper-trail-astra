"""Offline example and adversarial smoke test. Never invoked by the normal reader."""
import json, subprocess, sys, os, copy
from pathlib import Path

TEXT="""# Winter roofs
## Question
Do pale tiles cool a roof in winter?
## Design
A pilot paired 12 roofs on one street. Heat flux was recorded at noon.
## Observations
At noon pale roofs averaged 6 W/m² less heat flux than dark roofs.
Table A. Paired difference at noon: 5 W/m².
## Discussion
The authors suggest a local difference, not an annual saving.
No nighttime measurements were made.
"""
def run(base,*args,payload=None,code=0):
    p=subprocess.run([sys.executable,str(Path(__file__).with_name('notes.py')),'--base',str(base),*args],
                     input=json.dumps(payload,ensure_ascii=False) if payload else None,
                     capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONUTF8='1'))
    assert p.returncode==code,(args,p.returncode,p.stdout,p.stderr)
    return p.stdout

def main(base):
    base.mkdir(parents=True,exist_ok=False)
    inp=base/'input'
    inp.mkdir()
    (inp/'paper.md').write_text(TEXT,encoding='utf8')
    (inp/'case.json').write_text(json.dumps({'case_id':'example-only','output_contract':
        {'required_fields':['case_id','status','answer','claims','anchors','uncertainty']}}),encoding='utf8')
    run(base,'scan')
    def get(name):
        return json.loads((base/'output'/name).read_text(encoding='utf8'))
    assert get('result.json')['status']=='partial'
    assert 'D1.7' in run(base,'find','averaged')
    draft=dict(overview='单街道中午的屋顶热通量差异，正文与表中数值不一致，不能推及全年。',
        notes=[
          dict(id='Q',role='question',claim='浅色瓦能否在冬季降低屋面温度？',src=['D1.3']),
          dict(id='D',role='data',claim='同一街道的 12 个屋顶。',src=['D1.5::12 roofs on one street']),
          dict(id='M',role='method',claim='配对设计，正午测热通量。',src=['D1.5'],links=['D']),
          dict(id='F',role='finding',claim='浅色比深色低 6 W/m²，表 A 却列 5 W/m²。',condition='正午配对比较',
               state='conflict',why='正文与表格不一致，原文不足以裁决。',tags=['heat flux','热通量'],
               locator='Observations / Table A',links=['M','L'],src=['D1.7','D1.8']),
          dict(id='C',role='conclusion',claim='作者只提示局部差异，未主张全年节能。',src=['D1.10'],links=['F']),
          dict(id='L',role='limitation',claim='没有夜间测量。',src=['D1.11']),
          dict(id='U',role='limitation',claim='仪器型号未报告。',scope='全文逐行核查仪器及型号',state='not_reported')],
        status='success',fields={'answer':'@overview','claims':'@notes','anchors':'@evidence'},
        change='示例，核对正文与表 A')
    bad=copy.deepcopy(draft)
    bad['notes'][1]['src']=['D1.5::13 roofs']
    bad['notes'][3]['src']=['D1.7']
    bad['notes'][3]['claim']='正午差异 9 W/m²。'
    bad['notes'][4]['src']=['D1.999']
    bad['notes'][5]['links']=['absent']
    bad['notes'][6].pop('scope')
    run(base,'build',payload=bad)
    failures=get('audit.json')['errors']
    assert all(any(kind in f for f in failures) for kind in
          ['quote mismatch','need both','numbers outside','unknown source','invalid link','searched scope']),failures
    assert get('result.json')['status']=='partial'
    run(base,'check',code=1)
    run(base,'build',payload=draft)
    run(base,'check')
    good=get('result.json')
    assert good['case_id']=='example-only' and good['status']=='success'
    assert good['answer']==draft['overview'] and len(good['claims'])==7 and len(good['anchors'])==7
    assert get('audit.json')['missing_roles']==[] and len(good['changes'])==2
    assert 'Table A' in run(base,'find','热通量','--notes')
    original=(base/'output/result.json').read_bytes()
    run(base,'check')
    assert (base/'output/result.json').read_bytes()==original
    (inp/'paper.md').write_text(TEXT.replace('12 roofs','15 roofs'),encoding='utf8')
    assert 'changed or missing' in run(base,'check',code=1)
    (inp/'paper.md').write_text(TEXT,encoding='utf8')
    run(base,'check')
    print('PASS: 6 fault classes; source mutation detected; 7 notes, 7 anchors; read-only check; see',base/'output')

if __name__=='__main__':
    main(Path(sys.argv[1]))
