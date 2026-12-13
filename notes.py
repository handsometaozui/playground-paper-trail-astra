"""Paper Trail 1.0.0 — local, incremental, evidence-linked scientific notes."""
from pathlib import Path
import argparse, csv, json, re, sys, os, io
from collections import Counter,defaultdict
from source import index, digest, norm, render, run

VERSION='1.0.0'
ROLES='question data method finding conclusion limitation'.split()
FLAGS={'reported','inferred','conflict','uncertain','not_reported'}
SIGNAL=re.compile(r'however|although|except|only |fail|unclear|caveat|cannot|limitation|did not|in contrast|bias|assum|仅|但是|然而|局限|不足|未能|假设',re.I)
NUM=re.compile(r'(?<![A-Za-z0-9.])[+−-]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?%?')
def nums(s):
    return {m.group().replace('−','-').replace(',','') for m in NUM.finditer(norm(s).replace(' %','%'))}

def dump(x):
    return json.dumps(x,ensure_ascii=False,indent=2)
def load(p,default=None):
    return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else default
def save(p,x):
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(x if isinstance(x,str) else dump(x)+'\n',encoding='utf8')
    os.replace(tmp,p)
def spec(obj):
    if isinstance(obj,str):
        return {obj:None} if re.fullmatch(r'[\w.-]+',obj) else {}
    if isinstance(obj,list):
        fields={}
        for x in obj:
            if isinstance(x,str):
                fields[x]=None
            elif isinstance(x,dict):
                name=x.get('name') or x.get('key') or x.get('field') or x.get('field_name')
                fields.update({name:None} if isinstance(name,str) else spec(x))
        return fields
    if not isinstance(obj,dict):
        return {}
    if isinstance(obj.get('properties'),dict):
        return {k:None for k in obj['properties']} | spec(obj.get('required',[]))
    result={}
    for k,v in obj.items():
        if k in ('fields','required_fields','optional_fields','required','schema','result.json','result_schema','json_schema','output_fields') and isinstance(v,(list,dict)):
            result.update(spec(v))
        elif k not in ('type','$schema','additionalProperties','description','instructions') or not any(key in obj for key in ['properties','fields','required_fields']):
            result[k]=None
    return result

def format_row(r):
    pos=('p'+str(r['page'])) if r.get('page') else r['location']
    return f"{r['id']} {pos} {r.get('column','')} {r['kind']} {r['text']}"

def scan(a):
    case=load(inp/'case.json',{})
    contract=case.get('output_contract',{})
    cid=case.get('case_id',case.get('id'))
    files=sorted(p for p in inp.rglob('*') if p.is_file() and not p.is_symlink()
                 and p.resolve().is_relative_to(inp.resolve()) and p not in (inp/'case.json',inp/'task.md'))
    if a.files:
        files=[p for p in files if p.relative_to(inp).as_posix() in a.files]
    if (work/'state.json').exists() and not a.reset:
        raise ValueError('Existing state. Use show, or scan --reset to rebuild and clear notes.')
    print('case_id',cid,'contract',dump(contract),'files',[p.name for p in files])
    if (inp/'task.md').exists():
        print((inp/'task.md').read_text(encoding='utf-8-sig')[:4500])
    save(out/'result.json',{**spec(contract),'case_id':cid,'status':'partial','uncertainty':['Indexing in progress']})
    docs,rows=index(inp,work,files,a.ocr)
    # Embedded material is indexed by field path, never treat the task as a paper.
    from source import strings
    for key in a.inline:
        if key not in case:
            raise ValueError('Missing inline field '+key)
        d='D'+str(len(docs)+1)
        start=len(rows)
        for row in strings(case[key],'$.'+key):
            for i in range(0,len(row['text']),1100):
                rows.append(dict(row,id=f'{d}.{len(rows)+1}',text=row['text'][i:i+1100],part=i//1100+1,
                                 doc=d,kind='body',section=key,sid=d))
        docs.append(dict(id=d,file='case.json',field=key,blocks=len(rows)-start,sha256=digest(inp/'case.json'),warnings=[]))
    state=dict(version=VERSION,case_id=cid,contract=contract,docs=docs,notes={},fields={},headings={},skip={},
               overview='',limits=[],changes=[],status='partial',reason='Reading incomplete')
    save(work/'source.json',rows)
    save(work/'state.json',state)
    save(work/'fields.json',spec(contract))
    save(work/'patch.json',{'overview':'','notes':[],'fields':{},'limits':[]})
    publish(state,rows)
    outline(state,rows)
    print('Full text:',work/'source.txt','Contract skeleton:',work/'fields.json')

def relabel(s,rows):
    current={}
    for r in rows:
        d=r['doc']
        if r['kind']=='layout':
            r.update(sid=d+'.p'+str(r['page']),section='PDF layout · p'+str(r['page']))
            continue
        if r['id'] in s['headings']:
            name=s['headings'][r['id']]
            if name:
                current[d]=(r['id'],name)
                r['kind']='heading'
            else:
                r['kind']='body'
        elif r['kind']=='heading':
            current[d]=(r['id'],r['section'])
        r['sid'],r['section']=current.get(d,(d,r['section'] if r['sid']==d else 'front'))

def outline(s,rows):
    for doc in s['docs']:
        print(doc['id'],doc['file'],doc['blocks'],'blocks',doc['warnings'][:8])
    for r in rows:
        if r['kind'] in ('heading','caption'):
            print(format_row(r)[:125])
    print('notes',list(s['notes']),'status',s['status'])

def search(a,rows,s):
    if a.cmd=='show':
        outline(s,rows)
        return
    if a.cmd=='page':
        doc=next(d for d in s['docs'] if d['id']==a.doc)
        path=inp/doc['file']
        if path.suffix.lower()!='.pdf' or a.page<1:
            raise ValueError('page requires a PDF and a positive page')
        if a.layout:
            print(run(['pdftotext','-layout','-f',str(a.page),'-l',str(a.page),str(path),'-']).decode('utf8','replace'))
        else:
            print(render(path,a.page,work/f'{a.doc}-p{a.page}'))
        return
    if a.notes:
        for n in load(out/'notebook.json')['notes']:
            if not a.query or re.search(a.query,dump(n),re.I):
                print(dump(n))
        return
    selected=[]
    for i,r in enumerate(rows):
        if a.doc and a.doc!=r['doc']:continue
        if a.page and r.get('page') not in a.page:continue
        if a.section and not re.search(a.section,r['section']+' '+r['sid'],re.I):continue
        if a.ids and r['id'] not in a.ids:continue
        if a.query and not re.search(a.query,r['text'],re.I):continue
        if a.cues and not SIGNAL.search(r['text']):continue
        for j in range(max(i-a.around,0),min(i+a.around+1,len(rows))):
            if rows[j]['doc']==r['doc'] and (not selected or j>selected[-1]):
                selected.append(j)
    prev=None
    for i in selected[a.start:a.start+a.limit]:
        r=rows[i]
        if r['sid']!=prev:
            prev=r['sid']
            print('##',prev,r['section'])
        print(format_row(r))
    print('matched',len(selected),'offset',a.start,'limit',a.limit)

def update(s,rows,patch):
    ids={r['id'] for r in rows}
    allowed={'notes','delete','overview','fields','headings','skip','limits','change','status','reason'}
    if set(patch)-allowed:
        raise ValueError('unknown patch keys '+str(set(patch)-allowed))
    for k in ('fields','headings','skip'):
        if k in patch:
            if not isinstance(patch[k],dict):raise ValueError(k+' needs object')
            if k=='headings' and not set(patch[k])<=ids:raise ValueError('unknown heading ID')
            s[k].update(patch[k])
    if 'limits' in patch and not isinstance(patch['limits'],list):raise ValueError('limits needs array')
    for k in ('overview','limits'):
        if k in patch:s[k]=patch[k]
    for key in patch.get('delete',[]):
        s['notes'].pop(key,None)
    changes=[]
    for n in patch.get('notes',[]):
        key=n['id']
        if not re.fullmatch(r'[\w.-]+',key) or not n.get('claim') or not n.get('role'):
            raise ValueError('need id, role, claim')
        if not isinstance(n.get('src',[]),list) or not all(isinstance(x,str) for x in n.get('src',[])):
            raise ValueError(key+' src needs array of ID or ID::exact quote')
        for k in ('tags','links'):
            if not isinstance(n.get(k,[]),list): raise ValueError(key+' '+k+' needs array')
        n.setdefault('state','reported')
        if n['state'] not in FLAGS:raise ValueError('state '+str(FLAGS))
        if s['notes'].get(key)!=n:
            changes.append(('edit ' if key in s['notes'] else 'add ')+key)
            s['notes'][key]=n
    status=patch.get('status','partial')
    if status not in ('success','partial','unable','refused'):raise ValueError('status invalid')
    s.update(status=status,reason=patch.get('reason','' if status=='success' else 'Review pending'))
    s['changes'].append(dict(revision=len(s['changes'])+1,actions=changes,deleted=patch.get('delete',[]),
                             sections=list(patch.get('headings',{})),fields=list(patch.get('fields',{})),
                             message=patch.get('change',''),status=status))

def verify(s,rows):
    errors=[]; review=[]; notes=[]; covered=defaultdict(list)
    lookup={r['id']:r for r in rows}
    claims={}; roles=set()
    for doc in s['docs']:
        p=inp/doc['file']
        if not p.is_file() or digest(p)!=doc.get('sha256'):
            errors.append(doc['id']+' changed or missing source, rescan')
        if not doc['blocks'] or doc.get('error'):
            review.append(doc['id']+' unreadable or empty')
            if not s['limits']:errors.append(doc['id']+' explain scope or failure in limits')
    if not rows:errors.append('No readable material')
    if not s['notes']:errors.append('No notes yet')
    if not s['overview']:review.append('Missing synthesis')
    for key,n in s['notes'].items():
        def err(msg):errors.append(key+' '+msg)
        def warn(msg):review.append(key+' '+msg)
        evidence=[]
        for ref in n.get('src',[]):
            rid,sep,q=ref.partition('::')
            r=lookup.get(rid)
            if not r:
                err('unknown source '+rid)
                continue
            q=norm(q) if sep else r['text']
            start=r['text'].find(q)
            if not q or start<0:
                err('quote mismatch '+rid+' reread block')
                continue
            if len(q)<6:warn('short excerpt '+rid)
            if r['text'].count(q)>1:warn('repeated excerpt '+rid)
            if r['mode']=='ocr' or r.get('margin'):warn('verify original '+rid)
            if r['mode']=='layout' and not n.get('locator'):warn('specify table, row and column '+rid)
            if r['kind']=='heading':warn('heading alone is weak '+rid)
            ev={k:v for k,v in r.items() if k not in ('text','margin')}
            ev.update(quote=q,start=start,end=start+len(q),file=s['docs'][int(r['doc'][1:])-1]['file'])
            evidence.append(ev)
            if key not in covered[r['sid']]:covered[r['sid']].append(key)
        if n['state']=='not_reported':
            if not n.get('scope'):err('record searched scope')
        elif not evidence:err('missing support')
        if n['state']=='conflict' and len({(e['id'],e['start']) for e in evidence})<2:err('need both sources')
        if n['state'] in ('conflict','uncertain','inferred') and not n.get('why'):err('needs why')
        if n['role']=='finding' and not n.get('condition'):warn('missing condition or comparator')
        cited=' '.join(e['quote'] for e in evidence)
        extra=nums(n['claim']+' '+n.get('condition',''))-nums(cited)
        if extra:
            msg='numbers outside quotes '+str(sorted(extra))
            if n.get('calculation'):warn(msg+' check derivation')
            else:err(msg)
        if re.search(r'cause[sd]?|causal|导致|引起|证明',n['claim'],re.I):warn('check strength/design')
        for link in n.get('links',[]):
            if link not in s['notes'] or link==key:err('invalid link '+link)
        signature=norm(n['claim']).casefold()
        if signature in claims:warn('duplicate of '+claims[signature])
        claims[signature]=key
        roles.add(n['role'])
        notes.append(dict(n,evidence=evidence))
    sections=[]
    for r in rows:
        if r['kind']=='layout' and not covered[r['sid']]:continue
        if sections and sections[-1]['id']==r['sid']:continue
        sid=r['sid']
        sections.append(dict(id=sid,title=r['section'],first=r['id'],notes=covered[sid],skip=s['skip'].get(sid,'')))
    gaps=[o['id'] for o in sections if not o['notes'] and not o['skip']]
    extra=nums(str(s['overview']))-nums(' '.join(e['quote'] for n in notes for e in n['evidence']))
    if extra:review.append('overview numbers not in evidence '+str(sorted(extra)))
    return notes,sections,dict(errors=errors,review=review,unlinked_sections=gaps,
            missing_roles=[r for r in ROLES if r not in roles],note_count=len(notes),
            anchors=sum(len(n['evidence']) for n in notes),contract_keys=list(spec(s['contract'])))

def schema_issues(obj, schema, path='$'):
    if not isinstance(schema,dict):return []
    issues=[]
    checks={'object':dict,'array':list,'string':str,'number':(int,float),'integer':int,'boolean':bool,'null':type(None)}
    t=schema.get('type')
    if isinstance(t,str) and t in checks and (not isinstance(obj,checks[t]) or t in ('number','integer') and isinstance(obj,bool)):
        return [path+' expected '+t]
    if isinstance(schema.get('enum'),list) and obj not in schema['enum']:issues.append(path+' violates enum')
    if isinstance(obj,dict):
        props=schema.get('properties',{})
        if isinstance(props,dict):
            if isinstance(schema.get('required'),list):
                for k in schema['required']:
                    if isinstance(k,str) and k not in obj:issues.append(path+' missing '+k)
            if schema.get('additionalProperties') is False:
                for k in obj.keys()-props.keys():issues.append(path+' unexpected '+k)
            for k,v in props.items():
                if k in obj:issues+=schema_issues(obj[k],v,path+'.'+k)
    if isinstance(obj,list) and 'items' in schema:
        for i,v in enumerate(obj):
            issues+=schema_issues(v,schema['items'],path+'['+str(i)+']')
    return issues

def expand(x,library):
    if isinstance(x,list):return [expand(v,library) for v in x]
    if isinstance(x,dict):return {k:expand(v,library) for k,v in x.items()}
    if isinstance(x,str) and x.startswith('@') and x[1:] in library:return library[x[1:]]
    return x

def publish(s,rows):
    relabel(s,rows)
    notes,sections,audit=verify(s,rows)
    lookup={n['id']:n for n in notes}
    order={r['id']:i for i,r in enumerate(rows)}
    notes.sort(key=lambda n:min((order[e['id']] for e in n['evidence']),default=len(rows)))
    card=defaultdict(list); terms=defaultdict(list); anchors=[]
    for n in notes:
        card[n['role']].append(dict(id=n['id'],claim=n['claim'],condition=n.get('condition',''),state=n['state'],
                                   sources=[e['id'] for e in n['evidence']]))
        for tag in n.get('tags',[]):
            if n['id'] not in terms[tag.casefold()]:terms[tag.casefold()].append(n['id'])
        anchors.extend(dict(note=n['id'],**e) for e in n['evidence'])
    limits=list(s['limits'])+[n['id']+' '+n['claim'] for n in notes if n['state'] in ('not_reported','uncertain','conflict')]
    book=dict(overview=s['overview'],sections=sections,card=card,notes=notes,index=terms)
    lib=dict(book,main_result=book,result=book,summary=s['overview'],evidence=anchors,sources=s['docs'],
             uncertainty=limits,changes=s['changes'],**{'note.'+k:v for k,v in lookup.items()})
    result=spec(s['contract'])
    for k in result:
        if k in lib:result[k]=lib[k]
    result.update(expand(s['fields'],lib))
    missing=[k for k,v in result.items() if v in (None,'') and k not in ('status','case_id','reason')]
    audit['unfilled_fields']=missing
    if missing:audit['errors'].append('empty contract fields '+str(missing))
    if s['case_id'] is None:audit['review'].append('no case_id supplied')
    status=s['status']
    if status=='success' and audit['errors']:status='partial'
    reason=s['reason']
    if status!='success' and audit['errors']:reason=(reason+' / '+'; '.join(audit['errors'][:5])).strip(' /')
    base=dict(case_id=s['case_id'],status=status,reason=reason,main_result=book,evidence=anchors,
              sources=s['docs'],uncertainty=limits,changes=s['changes'],artifacts=['notes.md','notebook.json','index.tsv','audit.json'])
    base.update(result)
    base['case_id']=s['case_id']
    if not s['fields'].get('status') or status!=s['status'] or (status!='success' and base['status'] in ('success','成功')):base['status']=status
    if not s['fields'].get('reason') or status!=s['status']:base['reason']=reason
    schema=s['contract']
    if isinstance(schema,dict) and 'properties' in schema:
        if schema.get('additionalProperties') is False:
            base={k:v for k,v in base.items() if k in schema['properties'] or k=='case_id'}
        problems=schema_issues(base,schema)
        audit['errors']+=problems
        if problems and status=='success':
            status='partial'
            reason='; '.join(problems[:4])
            if 'status' in base:base['status']=status
            if 'reason' in base:base['reason']=reason
    audit.update(status=status,version=VERSION)
    save(work/'source.txt','\n'.join(map(format_row,rows))+'\n')
    save(out/'notebook.json',dict(book,sources=s['docs'],case_id=s['case_id'],uncertainty=limits,
                                  changes=s['changes'],status=status,reason=reason))
    save(out/'audit.json',audit)
    save(out/'result.json',base)
    md=[f"# {s['case_id']} · {status}",reason,s['overview'],'## Paper card']
    for role,entries in card.items():
        md.append('**'+role+'**  '+' · '.join(f"[{v['id']}](#n-{v['id']}) {v['claim']} ({v['state']})" for v in entries))
    md.append('## Reading order')
    seen=set()
    for sec in sections+[dict(id='?',title='Unlocated / absence',notes=[n['id'] for n in notes if not n['evidence']],skip='')]:
        if sec['id']=='?' and not sec['notes']:continue
        md.append('### '+sec['id']+' · '+sec['title'])
        if not sec['notes']:md.append(sec['skip'] or 'No direct note')
        for key in sec['notes']:
            n=lookup[key]
            if key in seen:
                md.append(f"↳ [{key}](#n-{key}) {n['claim']}")
                continue
            seen.add(key)
            md.append(f"""<a id="n-{key}"></a>\n**{key} · {n['role']} · {n['state']}**  {n['claim']}""")
            for k,v in n.items():
                if k not in ('id','role','state','claim','src','evidence') and v:md.append(f"- {k} · "+(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)))
            for e in n['evidence']:
                dest=e['file']+(' p.'+str(e['page']) if e.get('page') else '')
                md.append(f"> {e['quote']}\n>\n> — {e['id']} · {dest} · {e['section']} · {e['location']}")
    md+=['## Boundaries']+list(map(str,limits))+['## Index']+[t+' · '+', '.join(ids) for t,ids in sorted(terms.items())]
    save(out/'notes.md','\n\n'.join(md)+'\n')
    stream=io.StringIO()
    w=csv.writer(stream,delimiter='\t',lineterminator='\n')
    w.writerow('id role state tags claim condition anchors'.split())
    for n in notes:
        cells=[n['id'],n['role'],n['state'],' / '.join(n.get('tags',[])),n['claim'],n.get('condition',''),','.join(e['id'] for e in n['evidence'])]
        w.writerow([("'"+v if v.lstrip().startswith(('=','+','-','@')) else v) for v in cells])
    save(out/'index.tsv',stream.getvalue())
    save(work/'snapshot.json',base)
    print(dump(audit)[:3200])
    return audit

def main():
    global inp,out,work
    parser=argparse.ArgumentParser()
    parser.add_argument('--base',type=Path,help='use BASE/{input,work,output}')
    sub=parser.add_subparsers(dest='cmd',required=True)
    sc=sub.add_parser('scan')
    sc.add_argument('--reset',action='store_true')
    sc.add_argument('--files',nargs='+')
    sc.add_argument('--inline',nargs='+',default=[])
    sc.add_argument('--ocr',type=int,default=3)
    sub.add_parser('show')
    f=sub.add_parser('find')
    f.add_argument('query',nargs='?',default='')
    f.add_argument('--ids',nargs='+')
    f.add_argument('--doc')
    f.add_argument('--section')
    f.add_argument('--page',nargs='+',type=int)
    f.add_argument('--notes',action='store_true')
    f.add_argument('--cues',action='store_true')
    f.add_argument('--around',type=int,default=0)
    f.add_argument('--start',type=int,default=0)
    f.add_argument('--limit',type=int,default=22)
    p=sub.add_parser('page')
    p.add_argument('doc')
    p.add_argument('page',type=int)
    p.add_argument('--layout',action='store_true')
    b=sub.add_parser('build')
    b.add_argument('patch',nargs='?',default='-')
    sub.add_parser('check')
    a=parser.parse_args()
    inp,work,out=[(a.base/k if a.base else Path('/input' if k=='input' else '/app/'+k)) for k in ('input','work','output')]
    for p in (work,out):p.mkdir(parents=True,exist_ok=True)
    if a.cmd=='scan':
        scan(a)
        return
    s=load(work/'state.json')
    if not s:raise ValueError('run scan first')
    rows=load(work/'source.json')
    if a.cmd in ('find','show','page'):
        relabel(s,rows)
        search(a,rows,s)
    elif a.cmd=='build':
        patch=json.load(sys.stdin) if a.patch=='-' else load(Path(a.patch))
        update(s,rows,patch)
        audit=publish(s,rows)
        save(work/'state.json',s)
        save(work/f"revision-{len(s['changes']):03}.json",patch)
        if audit['errors']:print('Draft saved. Resolve errors before success.')
    else:
        relabel(s,rows)
        notes,_,audit=verify(s,rows)
        final=load(out/'result.json',{})
        if isinstance(s['contract'],dict) and 'properties' in s['contract']:
            audit['errors']+=schema_issues(final,s['contract'])
        if final!=load(work/'snapshot.json'):
            audit['review'].append('Manual changes to result.json. Check consistency with notebook and audit.')
        for k in spec(s['contract']):
            if k not in final or final[k] is None:audit['errors'].append('contract '+k)
        if 'case_id' not in final or final['case_id']!=s['case_id']:audit['errors'].append('case_id mismatch')
        if final.get('status') in ('success','成功') and s['status']!='success':audit['errors'].append('status disagreement')
        for name in ('notes.md','index.tsv','notebook.json','audit.json'):
            if not (out/name).is_file():audit['errors'].append('missing '+name)
        book=load(out/'notebook.json',{})
        if {n['id']:n for n in book.get('notes',[])}!={n['id']:n for n in notes}:
            audit['errors'].append('notebook differs from verified notes')
        print('result keys',list(final),'status',final.get('status'),dump(audit)[:3500])
        if audit['errors']:sys.exit(1)

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
    try:main()
    except (ValueError,OSError,KeyError,TypeError,re.error,StopIteration) as exc:
        sys.exit(f'{type(exc).__name__}: {exc}')
