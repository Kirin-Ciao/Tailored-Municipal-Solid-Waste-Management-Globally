"""Deterministic random-forest building blocks for country cross-sections."""
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import sklearn, pickle, hashlib, json

TARGETS='TOTAL FOOD GLASS METAL PAPER PLASTIC RUBBER WOOD YARD OTHER'.split()
# Complete cases, original training count, features, split seed, forest seed, trees, features per split.
SPECS=dict(zip(TARGETS,[(171,136,200,42,42,350,35),(140,112,200,42,42,300,30),
 (133,106,198,9,42,300,38),(133,106,198,1,10,100,1.0),(139,111,198,0,1,100,1.0),
 (138,110,198,4,42,100,1.0),(40,32,198,1658,42,100,1.0),(54,43,198,34,42,100,1.0),
 (33,26,198,8,42,100,1.0),(139,111,198,9,45,100,1.0)]))
KEYS=['iso3','ssp','year']
MASSES=[t.lower()+'_t' for t in TARGETS[1:]]
def params(t):
    _,_,_,_,seed,n,m=SPECS[t]
    return RandomForestRegressor(n_estimators=n,max_features=m,random_state=seed).get_params()
def original(folder,t):
    table=pd.read_csv(Path(folder)/f'SSP2_{t}.csv')
    historical=table[table.year=='2010-2020'].copy()
    historical['csv_record']=historical.index+2
    assert len(historical)==217 and historical.REGION.is_unique
    data=historical.dropna().set_index('REGION')
    n,nt,_,seed,*_=SPECS[t]
    train,test=train_test_split(data.index.tolist(),test_size=.2,random_state=seed)
    assert len(data)==n and len(train)==nt
    return historical.set_index('REGION'),train,test
def read_features(folder):
    future=[]
    hist=None
    for i in range(1,6):
        name=f'SSP{i}'
        use=pd.read_csv(Path(folder)/(name+'_USE.csv'))
        assert set(use.scenario)=={name}
        keys=list(use.columns[6:])
        assert len(keys)==200 and 'TOTAL' not in keys
        h=use[use.year=='2010-2020'].set_index('REGION')[keys]
        assert len(h)==217 and h.index.is_unique
        if hist is not None:pd.testing.assert_frame_equal(h.sort_index(),hist.sort_index(),check_exact=True)
        else:hist=h
        for yr in [2030,2040,2050]:
            d=use[use.year==str(yr)].dropna(subset=keys).copy()
            assert len(d)==171 and set(d.REGION)==set(hist.dropna().index)
            d['year']=yr
            future.append(d.rename(columns={'REGION':'iso3','scenario':'ssp'})[KEYS+keys])
    fut=pd.concat(future,ignore_index=True)
    assert len(fut)==2565 and not fut.duplicated(KEYS).any()
    return hist,fut
def fold_map(countries):
    # Freeze a balanced grouping by country with no label or scenario information.
    ordered=sorted(set(countries),key=lambda s:hashlib.sha256(('msw-iso5-v1/'+s).encode()).hexdigest())
    return {c:1+i%5 for i,c in enumerate(ordered)}
def stats(y,p):
    y=np.asarray(y,float);p=np.asarray(p,float)
    assert np.isfinite(y).all() and np.isfinite(p).all() and len(y)==len(p)
    if not len(y):return dict(n=0,mae_t=np.nan,rmse_t=np.nan,r2=np.nan,warning='no eligible records')
    flat=np.ptp(y)<=max(1.e-10,1.e-10*abs(y.mean()))
    return dict(n=len(y),mae_t=mean_absolute_error(y,p),rmse_t=mean_squared_error(y,p)**.5,
        r2=r2_score(y,p) if len(y)>=2 and not flat else np.nan,
        warning='constant or singleton' if flat else 'small n < 20' if len(y)<20 else '')
def fit_one(t,X,y,ids,features):
    if sklearn.__version__!='1.3.0':raise RuntimeError('Expected scikit-learn 1.3.0')
    assert len(set(ids))==len(ids) and len(ids)>1
    xx=X.loc[ids,features];yy=y.loc[ids]
    assert np.isfinite(xx.values).all() and np.isfinite(yy.values).all() and (yy>=0).all()
    return RandomForestRegressor(**params(t)).fit(xx,yy)
def finalize(frame):
    d=frame.copy()
    assert len(d)==2565 and not d.duplicated(KEYS).any()
    assert (d.groupby('ssp').size()==513).all() and (d.groupby(['ssp','year']).iso3.nunique()==171).all()
    assert np.isfinite(d[MASSES+['independent_total_t']]).all().all() and (d[MASSES+['independent_total_t']]>=0).all().all()
    d['total_mass']=d[MASSES].sum(axis=1)
    assert (d.total_mass>0).all()
    comps=[t.lower() for t in TARGETS[1:]]
    d[comps]=d[MASSES].to_numpy()/d[['total_mass']].to_numpy()
    assert np.max(abs(d[comps].sum(axis=1)-1))<1e-12
    d['total_gap_t']=d.independent_total_t-d.total_mass
    d['total_gap_pct']=100*d.total_gap_t/d.total_mass
    return d
def predict_from_models(models,fut):
    d=fut[KEYS].copy()
    for t,model in models.items():
        d['independent_total_t' if t=='TOTAL' else t.lower()+'_t']=model.predict(fut[list(model.feature_names_in_)])
    return finalize(d)

def stable_forest_bytes(raw):
    """Mask only unused leaf routing bytes and C struct padding of sklearn 1.3.0 trees.
    Input must be a trusted, just-fitted uncompressed forest serialized with protocol 5.
    The layout and all meaningful node fields are checked before any change.
    """
    import pickletools
    if sklearn.__version__!='1.3.0' or not raw.startswith(b'\x80\x05'):
        raise ValueError('Expected scikit-learn 1.3.0, pickle protocol 5')
    model=pickle.loads(raw)
    if type(model) is not RandomForestRegressor:
        raise TypeError('Expected a fitted random forest regressor')
    parts=[(i+9,len(b)) for o,b,i in pickletools.genops(raw) if o.name=='BYTEARRAY8']
    if len(parts)!=3*len(model.estimators_):raise ValueError('Unexpected buffer count')
    data=bytearray(raw)
    fields=('left_child','right_child','feature','threshold','impurity','n_node_samples','weighted_n_node_samples','missing_go_to_left')
    for i,est in enumerate(model.estimators_):
        state=est.tree_.__getstate__()
        nodes=state['nodes']
        dt=nodes.dtype
        if (dt.itemsize!=64 or dt.names!=fields or [dt.fields[k][1] for k in fields]!=list(range(0,57,8))
            or dt.fields[fields[-1]][0]!=np.dtype('uint8')):
            raise ValueError('Unexpected node schema')
        start,n=parts[i*3+1]
        if n!=nodes.nbytes:raise ValueError('Unexpected node size')
        array=np.frombuffer(data,dtype=dt,count=len(nodes),offset=start)
        if not np.array_equal(array,nodes):raise ValueError('Unexpected serialized tree contents')
        leaf=array['left_child']==-1
        if not np.array_equal(leaf,array['right_child']==-1) or not np.isin(array['missing_go_to_left'][~leaf],[0,1]).all():
            raise ValueError('Invalid child routing')
        a=array.view(np.uint8).reshape(-1,64)
        a[leaf,56]=0
        a[:,57:]=0
        if any(not np.array_equal(array[k],nodes[k]) for k in fields[:-1]) or not np.array_equal(array[~leaf],nodes[~leaf]):
            raise ArithmeticError('A split changed')
    return bytes(data)
def serialize_forest(model):
    return stable_forest_bytes(pickle.dumps(model,protocol=5))
