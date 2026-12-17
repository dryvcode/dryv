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
for op in ('SearchDrafts','GetDraft','FlexDrafts','KeysetDrafts','MyDrafts','RecentDrafts','StatusCounts','Statuses'):
    o=ir['operations']['drafts.'+op]
    o['facets']['http']['inputs']=[{'port':{'$ref':'#/operations/drafts.'+op,'direction':'input'},'source':{'kind':'body'}}]
ir['operations']['drafts.GetDraft']['facets']['http']['path']='/drafts/get'
for op in ('SearchDrafts','GetDraft','FlexDrafts','KeysetDrafts','MyDrafts','RecentDrafts','StatusCounts','Statuses'): ir['operations']['drafts.'+op]['facets']['http']['method']='POST'
json.dump(ir,open(proj+'/dryv.ir.yaml','w'))
cfg={'version':'dryv/v1alpha1','sources':{'authoring':{'main':{'type':'ir','path':'dryv.ir.yaml'}},'packs':{'local':{'path':'packs'}}},
'destinations':{'models':{'path':'out/models','imports':{'root':'src/dryv_entities','prefix':'dryv_entities','separator':'.','extension':'strip'}},'api':{'path':'out/api'}},'authoring':{'source':{'$ref':'#/sources/authoring/main'}},
'stores':{'main':{'database':'proof','admin_env':'ADMIN_URL','runtime_env':'RUNTIME_URL'}},
'packs':{
 'models':{'source':{'$ref':'#/sources/packs/local','path':'sqlalchemy'},'destination':{'$ref':'#/destinations/models'},'store':{'$ref':'#/stores/main'}},
 'api':{'source':{'$ref':'#/sources/packs/local','path':'fastapi'},'destination':{'$ref':'#/destinations/api'},'bind':{'operation.usecase':{'$ref':'#/packs/models'}}}}}
json.dump(cfg,open(proj+'/dryv.yaml','w'))
shutil.copytree(R+'packs/unit/persistence/sqlalchemy-models',proj+'/packs/sqlalchemy')
shutil.copytree(R+'packs/unit/backend/fastapi-backend',proj+'/packs/fastapi')
