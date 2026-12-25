"""Only update the rolling cache created by this workflow. Never change the forecast branch."""
import json,hashlib,subprocess as sp,re,os
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
branch='refs/heads/unfiltered-feed'
def git(*a):
 return sp.check_output(['git',*a]).decode().strip()
def airtime(r):
 assert re.fullmatch(r'20\d{6}-(07|10|13|16|19|22)',r['id'])
 return datetime.strptime(r['id'],'%Y%m%d-%H').replace(tzinfo=ZoneInfo('America/Chicago')).timestamp()
def retained(rows, now):
 # Seven-day, bounded playout cache. Never overwrite an immutable episode.
 keys=[r['id'] for r in rows]
 assert len(set(keys))==len(keys), 'Duplicate episode identity'
 return sorted((r for r in rows if now-7*86400<airtime(r)<=now+172800),key=airtime)[-15:]

def main():
 data=Path('output/episode.mp4');row=json.loads(Path('output/receipt.json').read_text())
 e=json.load(open('studio/episode.json'))
 assert row['id']==e['id'] and row['title']==e['topic']
 assert row['bytes']==data.stat().st_size<45000000 and 115<=row['duration']<=200
 assert hashlib.sha256(data.read_bytes()).hexdigest()==row['sha256']
 now=datetime.now(timezone.utc).timestamp()
 # Exact independently decoded evergreen recovery; preserve original ID/airtime.
 late07=(row['id']=='20261214-07' and row['sha256']=='578efe03aac36eb68e7e16b1974f3820ad128d61797c60b37fb51e7d442aeec0' and row['bytes']==8854529 and -86400<airtime(row)-now<0)
 late10=(row['id']=='20261214-10' and row['sha256']=='d329bec5cb09466ef0807957de4e787c4a3105b13b40d5cb385d111585fab139' and row['bytes']==8193464 and -86400<airtime(row)-now<0)
 late13=(row['id']=='20261223-13' and row['sha256']=='c17dbebe0a7bf9274f64380351e82717294e5e6642456a564e6fcf47d351bb04' and row['bytes']==9200584 and -86400<airtime(row)-now<0)
 assert -21600<airtime(row)-now<172800 or late07 or late10 or late13
 old=git('ls-remote','origin',branch).split()
 base=old[0] if old else ''
 rows=[]
 if base:
  git('fetch','--depth=1','origin',branch)
  assert git('rev-parse','FETCH_HEAD')==base
  prev=json.loads(git('show',base+':index.json'))
  assert prev['format']=='SWC Unfiltered cache v1'
  rows=prev['episodes']
  assert set(git('ls-tree','--name-only',base).splitlines())=={'index.json'}|{r['id']+'.mp4' for r in rows}
  existing=next((r for r in rows if r['id']==row['id']),None)
  if existing is not None:
   assert existing==row, 'Immutable episode metadata changed'
   print('Episode already published',row['id']);return
 rows=retained(rows+[row],now)
 assert any(r['id']==row['id'] for r in rows), 'Episode outside bounded cache capacity; prior cache retained'
 rows=[r for r in rows if r['id']!=row['id']]
 os.environ['GIT_INDEX_FILE']=str(Path('.git/unfiltered-index').resolve())
 git('read-tree','--empty')
 def add(name,sha):git('update-index','--add','--cacheinfo','100644',sha,name)
 for r in rows:
  name=r['id']+'.mp4';add(name,git('rev-parse',base+':'+name))
 add(row['id']+'.mp4',git('hash-object','-w',str(data)))
 rows.append(row)
 Path('index.json').write_text(json.dumps(dict(format='SWC Unfiltered cache v1',episodes=sorted(rows,key=airtime))))
 add('index.json',git('hash-object','-w','index.json'))
 # Generated media only. Retain at most fifteen seven-day episodes.
 sha=git('-c','user.name=SWC Studio','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit-tree',git('write-tree'),'-m','Weather Unfiltered '+row['id'])
 git('push','--force-with-lease='+branch+':'+base,'origin',sha+':'+branch)
 assert git('ls-remote','origin',branch).split()[0]==sha
 print('Published',row['id'],row['sha256'],sha)
if __name__=='__main__':main()
