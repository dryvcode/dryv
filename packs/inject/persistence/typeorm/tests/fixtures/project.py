"""Build the project the conformance run generates: python project.py <contract-ir.json> <project-dir>."""
import json, sys, shutil, os
from pathlib import Path
R=str(Path(__file__).resolve().parents[6])+'/'
proj=sys.argv[2]
shutil.rmtree(proj, ignore_errors=True); os.makedirs(proj+'/packs')
ir=json.load(open(sys.argv[1]))
G='drafts'
ir['stores']={'main':{}}
ir['groups'][G]['facets']={'storage':{'namespace':G,'store':{'$ref':'#/stores/main'}}}
ir['features']={'drafts.Drafts':{'group':{'$ref':'#/groups/drafts'}}}
def http(op,method,path,fields,kinds):
    o=ir['operations']['drafts.'+op]
    o['feature']={'$ref':'#/features/drafts.Drafts'}
    o['facets']={'http':{'method':method,'path':path,'inputs':[{'port':{'$ref':'#/operations/drafts.'+op,'direction':'input','field':f},'source':{'kind':kinds.get(f,'query'),'name':f}} for f in fields]}}
http('SearchDrafts','GET','/drafts',['title','statuses','score','limit','offset'],{})
http('GetDraft','GET','/drafts/{id}',['id'],{'id':'path'})
ir['operations']['drafts.GetDraft']['facets']['http']['failures']=[{'failure':{'$ref':'#/failures/drafts.Gone'},'status':404}]
http('RecentDrafts','GET','/drafts/recent',[],{})
http('StatusCounts','GET','/drafts/status-counts',[],{})
http('Statuses','GET','/drafts/statuses',[],{})
http('FlexDrafts','GET','/drafts/flex',['sort','q','select'],{})
http('KeysetDrafts','GET','/drafts/keyset',['limit','after'],{})
http('MyDrafts','GET','/drafts/mine',[],{})
json.dump(ir,open(proj+'/dryv.ir.yaml','w'))
cfg={'version':'dryv/v1alpha1','sources':{'authoring':{'main':{'type':'ir','path':'dryv.ir.yaml'}},'packs':{'local':{'path':'packs'}}},
'destinations':{'src':{'path':'out/src'},'test':{'path':'out/test'}},'authoring':{'source':{'$ref':'#/sources/authoring/main'}},
'stores':{'main':{'database':'proof','admin_env':'ADMIN_URL','runtime_env':'RUNTIME_URL'}},
'packs':{
 'types':{'source':{'$ref':'#/sources/packs/local','path':'types'},'destination':{'$ref':'#/destinations/src'}},
 'entities':{'source':{'$ref':'#/sources/packs/local','path':'typeorm'},'destination':{'$ref':'#/destinations/src'},'store':{'$ref':'#/stores/main'},
   'destinations':{'test':{'$ref':'#/destinations/test'}},
   'bind':{'property.enum.types':{'$ref':'#/packs/types'},'property.types':{'$ref':'#/packs/types'}}}}}
json.dump(cfg,open(proj+'/dryv.yaml','w'))
shutil.copytree(R+'packs/inject/types/typescript',proj+'/packs/types')
shutil.copytree(R+'packs/inject/persistence/typeorm',proj+'/packs/typeorm')
