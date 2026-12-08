"""Resolve existing Android API declarations against Django without issuing requests."""
from pathlib import Path
import json,os,re
import django
from .common import ROOT,write_json

def main():
    django.setup()
    from django.urls import resolve,Resolver404
    base=ROOT/'app/src/main/java/com/example/vedaahar'
    rows=[]
    for source in base.rglob('*.kt'):
        for method,path in re.findall(r'@(GET|POST|PUT|PATCH|DELETE)\("([^"\n]+)"\)',source.read_text(encoding='utf8')):
            if source.name=='MapTilerCityResolver.kt' and path=='geocoding/{query}.json':
                assert 'https://api.maptiler.com/' in source.read_text(encoding='utf8')
                rows.append({'file':source.relative_to(ROOT).as_posix(),'method':method,'path':path,'resolved_method':True,
                    'external_contract':'Dedicated HTTPS MapTiler geocoding; not a Django route. Live provider/key availability unverified.'})
                continue
            url='/'+re.sub(r'\{[^}]+\}','1',path.lstrip('/'))
            candidates=[url,re.sub('/1/','/00000000-0000-4000-8000-000000000001/',url)]
            resolved=None
            for candidate in candidates:
                try:resolved=resolve(candidate);break
                except Resolver404:pass
            allowed=bool(resolved)
            if resolved:
                view=getattr(resolved.func,'cls',None) or getattr(resolved.func,'view_class',None)
                if view:
                    action=getattr(resolved.func,'actions',{}).get(method.lower())
                    allowed=method.lower() in getattr(view,'http_method_names',[]) and hasattr(view,action or method.lower())
            rows.append({'file':source.relative_to(ROOT).as_posix(),'method':method,'path':path,'resolved_method':allowed})
    write_json(Path(os.environ['PHASE7_ROOT'])/'api-contract.json',{'declarations':len(rows),'failed':sum(not row['resolved_method'] for row in rows),'routes':rows,
        'scope':'Route/method compatibility; response and ownership contracts exercised by Django/Android integration tests.'})
    return 0 if rows and all(row['resolved_method'] for row in rows) else 1

if __name__=='__main__':raise SystemExit(main())
