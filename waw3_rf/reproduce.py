"""Generate keyed projections from fixed forests or rebuild a dated cross-sectional snapshot."""
from pathlib import Path
import argparse, csv, hashlib, json, pickle, sys
from collections import defaultdict
import numpy as np
import pandas as pd
import sklearn
from openpyxl import load_workbook
from rf_core import TARGETS, KEYS, read_features, original, fold_map, fit_one, predict_from_models, stats, serialize_forest
from snapshot import decide
BASE=Path(__file__).resolve().parent
FIELDS=['total_msw_total_msw_generated_tons_year']+['composition_'+i+'_percent' for i in
 ['food_organic_waste','glass','metal','paper_cardboard','plastic','rubber_leather','wood','yard_garden_green_waste','other']]
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def records(f):
    with f.open(encoding='utf-8-sig',newline='') as fd:yield from csv.DictReader(fd)
def fmt(v):return str(v).replace('\n',' ').strip() if v is not None else ''


def baseline_rows(path):
    """Keep the original records when SD2 has both historical and updated rows."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book['Historical sample data'].iter_rows(max_col=16, values_only=True)
        header = next(rows)
        tagged = str(header[15]).strip().lower() == 'source'
        baseline = {}
        for row in rows:
            iso = row[0]
            if not iso:
                continue
            if tagged:
                source = str(row[15]).strip()
                if source == 'WAW 3.0':
                    continue
                if source != 'WAW 2.0':
                    raise ValueError(f'Unrecognized baseline source for {iso}: {source}')
            if iso in baseline:
                raise ValueError(f'Duplicate baseline for {iso}')
            baseline[iso] = row[:15]
        if len(baseline) != 217:
            raise ValueError(f'Expected 217 baseline rows, found {len(baseline)}')
        return baseline
    finally:
        book.close()


def split_metrics(target, X, y, keys, train, test):
    """Evaluate a separate fit on the original, target-specific country split."""
    if set(train).intersection(test) or y.loc[train + test].isna().any():
        raise ValueError(f'Invalid country split for {target}')
    estimator = fit_one(target, X, y, train, keys)
    for split, countries in [('train', train), ('test', test)]:
        observed = y.loc[countries].to_numpy(dtype=float)
        predicted = estimator.predict(X.loc[countries, keys])
        scores = stats(observed, predicted)
        yield dict(target=target, split=split, n=len(countries), r2=scores['r2'],
                   rmse_Mt=scores['rmse_t'] / 1e6, observed_sd_Mt=observed.std(ddof=1) / 1e6)


def updates(args,X):
    ids=set(X.dropna().index);folds=fold_map(ids)
    b=load_workbook(args.country,read_only=True,data_only=True)
    rows=list(b['Country dataset'].iter_rows(max_col=36,values_only=True))
    keys=rows[1];idx=[8,*range(23,31),35,*range(31,35)]
    assert keys[8]=='msw_total_msw_generated_tonnes_year'
    cb=defaultdict(list)
    for i,r in enumerate(b['Codebook'].iter_rows(min_row=2,max_col=13,values_only=True),2):
        if r[3] in {keys[j] for j in idx}:cb[r[1],r[3]].append([i,*map(fmt,r)])
    b.close()
    old={r['iso3c']:(i,r) for i,r in enumerate(records(args.w2/'country_level_data.csv'),2)}
    cb2=defaultdict(list)
    for i,r in enumerate(records(args.w2/'country_level_codebook.csv'),2):
        cb2[r['iso3c'],r['measurement']].append((i,r))
    aux = baseline_rows(args.history)
    assert len(rows)==219 and set(old)==set(aux)==set(X.index)=={r[0] for r in rows[2:]}
    src=[];history={}
    for t in TARGETS:
        d,tr,te=original(args.drivers,t)
        for iso in d.index:
            role='train' if iso in tr else 'test' if iso in te else 'excluded'
            history[iso,t]=dict(scope=iso in ids,fold=folds.get(iso),split=role,old_t=d.loc[iso,t] if role!='excluded' else None,
                               csv_path='SSP2_'+t+'.csv',csv_cell=str(d.loc[iso,'csv_record']),csv_t=d.loc[iso,t])
    for i,r in enumerate(rows[2:],3):
        iso=r[0]
        for j,(k,t) in enumerate(zip(idx,TARGETS+['TEXTILES','WEEE','HAZARDOUS','DIAPERS'])):
            p=cb[iso,keys[k]];n,w=old[iso];field=FIELDS[j] if j<10 else '';pairs=cb2[iso,field]
            src.append(dict(iso3=iso,target=t,in_scope=iso in ids,country=r[2],raw=r[k],w3_cell=f'R{i}C{k+1}',msw_cell='I'+str(i),
                year_cell='H'+str(i),reported_year=r[7],w3_rows=[v[0] for v in p],w3_years=[v[9] for v in p],
                w3_sources=[' '.join(v[10:13]) for v in p],w3_notes=[v[13] for v in p],w3_method=[' '.join(v[6:9]) for v in p],
                w2_record=n,w2_field=field,w2_raw=w.get(field),w2_rows=[a for a,v in pairs],w2_years=[v['year'] for a,v in pairs],
                ns_value=aux[iso][5+j] if j<10 else None,ns_cell=f'{iso} C{6+j}'))
    return pd.DataFrame(decide(src,history))
def load_models():
    config=json.loads((BASE/'models.json').read_text(encoding='utf-8'))
    models={}
    for t in TARGETS:
        f=BASE/'models'/(t+'.pkl')
        if digest(f)!=config[t]['sha256']:raise ValueError('Unexpected model digest for '+t)
        # Only use this command with a trusted checkout. A pickle can execute arbitrary code.
        model=pickle.loads(f.read_bytes())
        if list(model.feature_names_in_)!=config[t]['features']:raise ValueError('Feature order mismatch')
        models[t]=model
    return models
def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['predict','refit'])
    p.add_argument('--drivers',type=Path,required=True)
    p.add_argument('--country',type=Path)
    p.add_argument('--w2',type=Path)
    p.add_argument('--history',type=Path)
    p.add_argument('--version',choices=['old','main','strict','no2020_21'],default='main')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--validate',action='store_true')
    p.add_argument('--holdout', action='store_true',
                   help='Report separate training and test metrics on the original country splits.')
    a=p.parse_args()
    if a.holdout and (a.mode != 'refit' or a.version != 'main'):
        p.error('--holdout requires refit with --version main')
    if sklearn.__version__!='1.3.0' or sys.version_info[:2]!=(3,11):raise RuntimeError('Use Python 3.11 and scikit-learn 1.3.0')
    if not __debug__:p.error('Run without -O so the source and schema checks are enabled.')
    X,future=read_features(a.drivers)
    a.output.mkdir(exist_ok=False,parents=True)
    if a.mode=='predict':
        if a.version!='main' or a.validate:p.error('Distributed models are the main fit. Use refit for validation.')
        models=load_models()
    else:
        if not all((a.country,a.w2,a.history)):p.error('Supply country, w2 and history for refit')
        tdf=updates(a,X)
        tdf.to_csv(a.output/'audit.csv',index=False)
        config=json.loads((BASE/'models.json').read_text(encoding='utf-8'))
        split_rows = []
        models={};folds=fold_map(X.dropna().index);oof=pd.DataFrame(index=list(folds))
        for t in TARGETS:
            table=tdf[tdf.target.eq(t)&tdf.scope].set_index('iso3')
            y=table[a.version+'_t']
            src,train_ids,test_ids=original(a.drivers,t)
            ids=[i for i in src.index if i in y and pd.notna(y.loc[i])]
            keys=config[t]['features']
            if a.holdout and t != 'TOTAL':
                split_rows.extend(split_metrics(t, X, y, keys, train_ids, test_ids))
            models[t]=fit_one(t,X,y,ids,keys)
            (a.output/(t+'.pkl')).write_bytes(serialize_forest(models[t]))
            if a.validate:
                for j in range(1,6):
                    val=[i for i,n in folds.items() if n==j]
                    train=[i for i in ids if folds[i]!=j]
                    model=fit_one(t,X,y,train,keys)
                    oof.loc[val,t]=model.predict(X.loc[val,keys])
        if a.holdout:
            pd.DataFrame(split_rows).to_csv(a.output/'split_metrics.csv', index=False)
        if a.validate:
            oof['SUM9']=oof[TARGETS[1:]].sum(axis=1,min_count=9)
            oof.to_csv(a.output/'oof.csv',index_label='iso3')
            scored=[]
            for t in oof:
                ref='TOTAL' if t=='SUM9' else t
                common=tdf[(tdf.target==ref)&tdf.cv_scored_verified].set_index('iso3')
                scored.append(dict(target=t,**stats(common.main_t,oof.loc[common.index,t])))
            pd.DataFrame(scored).to_csv(a.output/'metrics.csv',index=False)
    projection=predict_from_models(models,future).sort_values(KEYS)
    projection.to_csv(a.output/'predictions.csv',index=False)
    print('Validated',len(projection),'projections,',len(models),'forests')
if __name__=='__main__':run()
