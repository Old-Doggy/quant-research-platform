"""Rebuild market snapshots from authenticated observations and explicit factors.

Fetch first with fetch_closeout_market.py. Stage and validate before --apply.
New financial fields remain missing unless independently supplied for that date.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/project_closeout_20261114'
PRICE=('open','high','low','close','pre_close')


def canonical(frame):
 result=frame.copy()
 result['trade_date']=pd.to_datetime(result.trade_date.astype(str),format='mixed',errors='raise').dt.strftime('%Y%m%d')
 if result.trade_date.duplicated().any():raise ValueError('duplicate source dates')
 if 'ts_code' in result and result.ts_code.nunique()!=1:raise ValueError('mixed source symbols')
 return result.sort_values('trade_date').reset_index(drop=True)


def merge_observations(old,new):
 old,new=canonical(old),canonical(new)
 if 'ts_code' in old and 'ts_code' in new and old.ts_code.iloc[0]!=new.ts_code.iloc[0]:raise ValueError('source symbol mismatch')
 result=old.set_index('trade_date').reindex(sorted(set(old.trade_date)|set(new.trade_date)))
 source=new.set_index('trade_date')
 for col in new.columns:
  if col=='trade_date':continue
  if col not in result:result[col]=np.nan
  if pd.api.types.is_numeric_dtype(result[col]):source[col]=pd.to_numeric(source[col],errors='raise').astype(float)
  result[col]=result[col].astype(new[col].dtype) if result[col].notna().all() and result[col].dtype!=new[col].dtype else result[col]
  result.loc[source.index,col]=source[col]
 return result.reset_index().reindex(columns=[*old.columns, *[c for c in new.columns if c not in old]])


def adjusted_observations(raw,factors,basis):
 raw=canonical(raw);factors=canonical(factors)
 aligned=pd.to_numeric(factors.set_index('trade_date').adj_factor.reindex(raw.trade_date),errors='coerce').to_numpy()
 if not np.isfinite(aligned).all() or (aligned<=0).any():raise ValueError('adjustment factor missing or invalid')
 if basis not in {'qfq','hfq'}:raise ValueError('unknown price basis')
 scale=aligned/(aligned[-1] if basis=='qfq' else 1.)
 result=raw.copy()
 for col in PRICE:
  if col in result:result[col]=pd.to_numeric(result[col],errors='coerce')*scale
 if 'change' in result:result['change']=result.close-result.pre_close
 return result


def validate(frame):
 values=frame[['open','high','low','close']].apply(pd.to_numeric,errors='coerce')
 if (frame.empty or frame.trade_date.duplicated().any() or not frame.trade_date.is_monotonic_increasing
     or (~np.isfinite(values)|values.le(0)).any().any()
     or values.high.lt(values[['open','close']].max(axis=1)).any()
     or values.low.gt(values[['open','close']].min(axis=1)).any()):
  raise ValueError('market quality failed')
 for col in ['vol','amount','turnover_rate']:
  if col in frame:
   present=frame[col].dropna();numeric=pd.to_numeric(present,errors='coerce')
   if (~np.isfinite(numeric)|numeric.lt(0)).any():raise ValueError('invalid activity')


def load_daily_groups(api):
 paths=sorted(p for p in (OUT/'source').glob(f'{api}-*.parquet') if p.stem.removeprefix(api+'-').isdigit())
 frames=[pd.read_parquet(p) for p in paths]
 merged=pd.concat(frames,ignore_index=True)
 if merged.duplicated(['ts_code','trade_date']).any():raise ValueError('duplicate downloaded keys')
 return {str(code):part.reset_index(drop=True) for code,part in merged.groupby('ts_code',sort=False)}


def stage():
 sys.path.insert(0,str(ROOT))
 daily=load_daily_groups('daily');basic=load_daily_groups('daily_basic');factors=load_daily_groups('adj_factor');funds=load_daily_groups('fund_daily')
 source=OUT/'staged';source.mkdir(exist_ok=True)
 oldroot=ROOT/'data';factorroot=Path('F:/tushare_15000_full_merged/adj_factor')
 files=sorted((oldroot/'daily_raw_merged').glob('*.parquet'))
 started=time.monotonic();records=[]
 def stock(path):
  code=path.stem;raw=canonical(pd.read_parquet(path));old_end=raw.trade_date.iloc[-1]
  completed=[source/folder/path.name for folder in ['daily_raw_merged','daily_qfq_merged','daily_hfq_merged']]
  if all(p.exists() for p in completed) and (source/'adjustment_factors'/path.name).exists():
   result=[]
   for p in completed:
    frame=canonical(pd.read_parquet(p));validate(frame)
    result.append(dict(file=f'data/{p.parent.name}/{p.name}',rows=len(frame),old_end=old_end,end=frame.trade_date.iloc[-1],sha256=sha256(p.read_bytes()).hexdigest()))
   return result
  repair=OUT/'source'/f'daily-{code}-repair.parquet'
  if repair.exists():raw=merge_observations(raw,pd.read_parquet(repair))
  if code in daily:raw=merge_observations(raw,daily[code].loc[daily[code].trade_date.gt(old_end)])
  if code in basic:
   b=basic[code].loc[basic[code].trade_date.gt(old_end) & basic[code].trade_date.isin(raw.trade_date)]
   fields=[c for c in b if c not in {'close','ts_code'}]
   if not b.empty:raw=merge_observations(raw,b[['ts_code',*fields]])
  # Do not update a legacy source directory: compose a new explicit factor snapshot.
  factor=canonical(pd.read_parquet(factorroot/path.name)[['trade_date','adj_factor']])
  factor=factor.loc[factor.trade_date.le(old_end)]
  if code in factors:factor=merge_observations(factor,factors[code][['trade_date','adj_factor']])
  factor=factor.loc[factor.trade_date.isin(raw.trade_date)]
  outputs={ 'daily_raw_merged':raw,
   'daily_qfq_merged':adjusted_observations(raw,factor,'qfq'),
   'daily_hfq_merged':adjusted_observations(raw,factor,'hfq')}
  result=[]
  for folder,frame in outputs.items():
   validate(frame)
   dest=source/folder/path.name;dest.parent.mkdir(exist_ok=True);frame.to_parquet(dest,index=False)
   result.append(dict(file=f'data/{folder}/{path.name}',rows=len(frame),old_end=old_end,end=frame.trade_date.iloc[-1],sha256=sha256(dest.read_bytes()).hexdigest()))
  dest=source/'adjustment_factors'/path.name;dest.parent.mkdir(exist_ok=True);factor.to_parquet(dest,index=False)
  return result
 with ThreadPoolExecutor(max_workers=4) as pool:
  for n,result in enumerate(pool.map(stock,files),1):
   records.extend(result)
   if n%400==0:print('stocks',n,'/',len(files),'seconds',round(time.monotonic()-started),flush=True)
 print('stock staging validated',flush=True)
 for n,path in enumerate(sorted((oldroot/'etf_daily').glob('*.parquet')),1):
  old=canonical(pd.read_parquet(path));code=path.stem.replace('_','.')
  if not old.ts_code.eq(code).all():raise ValueError('ETF symbol mismatch')
  end=old.trade_date.iloc[-1];updated=old
  if code in funds:
   new=funds[code].loc[funds[code].trade_date.gt(end)]
   if not new.empty:updated=merge_observations(old,new)
  validate(updated);dest=source/'etf_daily'/path.name;dest.parent.mkdir(exist_ok=True);updated.to_parquet(dest,index=False)
  records.append(dict(file=f'data/etf_daily/{path.name}',rows=len(updated),old_end=end,end=updated.trade_date.iloc[-1],sha256=sha256(dest.read_bytes()).hexdigest()))
  if n%500==0:print('funds',n,'seconds',round(time.monotonic()-started),flush=True)
 summary=dict(status='staged_validated',target='20261113',files=len(records),new_rows=sum(r['rows'] for r in records),records=records,
  source='Tushare HTTPS daily/adj_factor/daily_basic/fund_daily snapshots; historical factors from existing fetched source',
  financial_policy='New rows contain no carried-forward ROE, profit growth or shareholder data; not verified historical PIT.',
  precision='Adjusted OHLC stored without two-decimal rounding; qfq rebased over entire supplied history using latest observed factor.')
 (OUT/'maintenance-manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print('All staged data validated.',flush=True)


def apply():
 manifest=json.loads((OUT/'maintenance-manifest.json').read_text(encoding='utf-8'))
 if manifest['status']!='staged_validated':raise ValueError('stage first')
 paths=[r['file'] for r in manifest['records']]
 for record in manifest['records']:
  staged=OUT/'staged'/Path(record['file']).relative_to('data')
  if sha256(staged.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('staged checksum mismatch')
 backup=OUT/'market-before.zip'
 if backup.exists():raise FileExistsError('existing backup: inspect state rather than overwrite')
 with zipfile.ZipFile(backup,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  for relative in paths:z.write(ROOT/relative,relative)
 print('Original data backup complete.',flush=True)
 for n,record in enumerate(manifest['records'],1):
  target=ROOT/record['file'];staged=OUT/'staged'/target.relative_to(ROOT/'data')
  temp=target.with_suffix('.maintenance.tmp');shutil.copyfile(staged,temp);os.replace(temp,target)
  if n%3000==0:print('Applied',n,'/',len(paths),flush=True)
 factor_target=ROOT/'data/market_adjustment_factors';factor_target.mkdir(exist_ok=True)
 for path in (OUT/'staged/adjustment_factors').glob('*.parquet'):shutil.copyfile(path,factor_target/path.name)
 manifest['status']='applied';manifest['applied_at']=pd.Timestamp.now(tz='Asia/Shanghai').isoformat()
 (ROOT/'data/market_maintenance_manifest.json').write_text(json.dumps({k:v for k,v in manifest.items() if k!='records'},ensure_ascii=False,indent=2),encoding='utf-8')
 (OUT/'maintenance-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Market maintenance applied with original backup.',flush=True)

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
 apply() if args.apply else stage()
