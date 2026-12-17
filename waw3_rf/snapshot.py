"""Select one dated historical snapshot per country/target. Never close a partial profile.
The source schema uses Country dataset H, I, X:AI and AJ. All output labels are tonnes/year.
"""
import math,re
from collections import defaultdict

# Scope decisions based solely on the WAW3 Codebook notes and method fields.
# Documented comprehensive estimates such as a sum of recovered and disposed streams
# or Chile's adjustment for collection coverage are retained.
GEN_GROUPS={
 'household_only':'BHR GHA KGZ MAR MDV MNG TGO UKR',
 'collected_or_disposed_only':'AUS BWA CUB ECU ISR KAZ KWT MUS TJK VEN ZMB ZAF',
 'not_traceable_historical_msw':'NGA ZWE',
}
COMP_GROUPS={
 'all_waste_not_msw':'SGP PRI',
 'local_only':'BDI BEL COL NGA MYS',
 'household_only':'BLZ CAN GBR MAR PAN PER SLB URY',
}
# No re-allocation without an explicit, mutually exclusive breakdown.
INCOMP={
 'FOOD':'BRA BWA CZE FIN IND POL STP TON VEN VUT ZWE',
 'WOOD':'TZA BDI',
 'PLASTIC':'SDN',
 'GLASS':'SDN',
 'METAL':'VEN',
 'OTHER':'LBN VEN',
}
PROXY_GEN={'COM','TJK'}
PROXY_COMP={'ETH','IND','LBY','MAR','MWI','NGA','TUR'}
SPAN_COMP={'FIN'}
def classify(groups,iso):
    return next((name for name,countries in groups.items() if iso in countries.split()),'')
def number(v):return isinstance(v,(float,int)) and math.isfinite(v)
def year_list(ys):return sorted(set(int(str(y)) for y in ys if re.fullmatch(r'(?:19|20)\d{2}',str(y))))
def single(ys):
    ds=year_list(ys)
    return ds[0] if len(ds)==1 else None
def flagged(ys):return any(x in [2020,2021] for x in ys)
def date_status(t,iso,yr,old,old_yrs,raw,old_value):
    if not old:return 'first_for_target'
    if not old_yrs:
        if iso=='OMN':return 'dated_vs_undated'
        return 'old_year_unknown'
    if yr<max(old_yrs):
        return 'earlier' if yr<min(old_yrs) else 'old_date_ambiguous'
    if yr>max(old_yrs):return 'newer'
    if math.isclose(raw,old_value,abs_tol=1.e-10,rel_tol=1.e-12):return 'duplicate'
    if len(old_yrs)>1:return 'old_date_ambiguous'
    return 'same_year_revision'
def decide(db,history,liberal=False):
    """db includes evidence on all 217 source units; history is keyed by ISO and target."""
    grouped=defaultdict(dict)
    for r in db:grouped[r['iso3']][r['target']]=r
    results=[]
    for iso,p in sorted(grouped.items()):
        g=p['TOTAL']
        genyears=year_list([g['reported_year']]); gy=single(genyears)
        alt_gy=year_list(g['w3_years'])
        oldg=history[iso,'TOTAL']
        ogyears=year_list(g['w2_years']) if iso!='OMN' else []
        ogy=single(ogyears)
        gen_conflict=bool(gy and alt_gy!=[gy])
        profile=[r for t,r in p.items() if t!='TOTAL' and number(r['raw'])]
        comps=[r for r in profile if (iso,r['target']) in history]
        pyears=set(str(y) for r in comps for y in r['w3_years'] if y)
        ng='|'.join(sorted(pyears))
        gen_ok=False
        for t,r in p.items():
            if (iso,t) not in history:continue
            h=history[iso,t]
            scope=bool(h['scope'])
            assert scope==r['in_scope']
            old_t=h['old_t'] if number(h['old_t']) else None
            was=old_t is not None
            isg=t=='TOTAL'
            raw=r['raw']; oldv=r['ns_value']
            cyrs=year_list(r['w3_years'])
            cy=None if isg else single(cyrs)
            yr=gy if isg else cy
            oldyrs=(ogyears if isg else year_list(r['w2_years']) if iso!='OMN' else [])
            ocy=single(oldyrs) if not isg else None
            onew=oldv if isg or oldv is None else oldv/100
            if was:assert number(onew) and math.isclose(old_t,onew if isg else onew*oldg['old_t'],abs_tol=.01,rel_tol=1e-7),(iso,t)
            # Disallow imputed zeros. Preserve original labels in the absence of a usable new value.
            test_raw=number(raw)
            invalid=test_raw and ((isg and raw<=0) or (not isg and not 0<=raw<=1))
            source_ok=bool(''.join(r['w3_sources']).strip())
            qualifier=classify(GEN_GROUPS if isg else COMP_GROUPS,iso)
            if not isg and iso in INCOMP.get(t,'').split():qualifier=qualifier or 'mixed_or_partial_category'
            proxy=iso in (PROXY_GEN if isg else PROXY_COMP)
            extra=' '.join(r['w3_notes']+r['w3_method'])
            proxy=proxy or bool(re.search('year refers to publication|date of measurement is unspecified',extra,re.I))
            span=not isg and iso in SPAN_COMP
            interval=any(re.search(r'\d{4}[-–]\d{4}',y) for y in r['w3_years'])
            timecase=date_status(t,iso,yr,was,oldyrs,raw,onew) if yr and test_raw and not invalid else ''
            if not scope:why='outside_171'
            elif not test_raw:why='no_observation'
            elif invalid:why='invalid_value'
            elif interval:why='interval_year'
            elif not yr:why='no_single_year'
            elif not source_ok:why='no_source'
            elif timecase in ('earlier','old_year_unknown','old_date_ambiguous','duplicate'):why=timecase
            elif qualifier and not liberal:why=qualifier
            elif not isg and not number(gen_t):why='no_generation_pair'
            else:why='accepted'
            ok=why=='accepted'
            if isg:
                gen_ok=ok
                gen_t=raw if ok else old_t
                gen_y=gy if ok else ogy
                gen_src='WAW3' if ok else 'original' if was else ''
                gen_proxy=proxy and ok
                gen_uncert=ok and (gen_conflict or gen_proxy)
                gen_dates=sorted(set(genyears+alt_gy)) if ok else ogyears
                gen_approx=bool(re.search(r'estimat|modelled|modeled|extrapolat|calculated|assum|population|per capita|per person|kg/cap|kg/person',extra,re.I)) and ok
            new_t=(gen_t if isg else gen_t*raw) if ok else old_t
            used_g_y=gen_y if ok else ogy if was else None
            used_c_y=cy if ok else ocy if was else None
            gen_dates_used=gen_dates if ok else ogyears if was else []
            comp_dates_used=[] if isg else cyrs if ok else oldyrs if was else []
            is_cross=used_g_y!=used_c_y if not isg and used_g_y and used_c_y else None
            mixed=not isg and ok and not gen_ok
            uncertain=(gen_uncert or not used_g_y or (not isg and (proxy or span or not cy))) if ok else None
            strict_ok=ok and (isg or (is_cross is False and not uncertain))
            strict_t=new_t if strict_ok else old_t
            pandemic_g=flagged(gen_dates_used)
            pandemic_c=flagged(comp_dates_used)
            pandemic=pandemic_g or pandemic_c or (span and ok)
            cov_t=None if pandemic else new_t
            if not scope:main_role='outside'
            elif ok:main_role='waw3_new_target' if not was else 'waw3_replaced'
            elif was:main_role='old_retained'
            else:main_role='no_label'
            if strict_ok:sreason='accepted'
            elif not ok:sreason=why
            elif uncertain:sreason='reference_not_demonstrably_same'
            else:sreason='cross_year'
            source_years='|'.join(str(y) for y in oldyrs)
            result=dict(iso3=iso,country=r['country'],target=t,scope=scope,x_proxy_year=2020,
             source_file='Country Level Data & Codebook.xlsx',source_cell=r['w3_cell'],generation_cell=g['msw_cell'],gen_year_cell=r['year_cell'],
             codebook_rows='|'.join(map(str,r['w3_rows'])),generation_codebook_rows='|'.join(map(str,g['w3_rows'])),
             source_raw=raw,source_unit='t/year' if isg else 'fraction by weight (0–1)',source_value_present=test_raw,source_zero=test_raw and raw==0,
             reported_generation_year=g['reported_year'],codebook_generation_years='|'.join(g['w3_years']),reported_composition_years='' if isg else '|'.join(r['w3_years']),
             w3_generation_t=g['raw'],w3_profile_year=ng,w3_profile_has_value=bool(comps),w3_profile_same_H=bool(comps and gy and ng==str(gy)),
             w3_9sum_partial=sum(z['raw'] for z in comps) if comps else None,w3_9count=len(comps),w3_13sum_partial=sum(z['raw'] for z in profile) if profile else None,w3_13count=len(profile),
             split_categories='|'.join(z['target'] for z in profile if (iso,z['target']) not in history),
             old_csv=h['csv_path'],old_csv_cell=h['csv_cell'],old_csv_raw_t=h['csv_t'],old_t=old_t,old_member=was,old_split=h['split'],old_ns_cell=r['ns_cell'],old_ns_raw=r['ns_value'],
             old_w2_record=r['w2_record'],old_w2_field=r['w2_field'],old_w2_raw=r['w2_raw'],old_w2_codebook_rows='|'.join(map(str,r['w2_rows'])),
             old_generation_year=ogy,old_fraction_years=source_years if not isg else '',old_generation_year_evidence='W2 value match' if ogy else 'unresolved',
             w3_time_comparison=timecase,scope_issue=qualifier,publication_proxy=proxy,span_in_notes=span,gen_date_conflict=gen_conflict,source_identified=source_ok,
             main_reason=why,main_status=main_role,main_adopted=ok,main_t=new_t,main_train=new_t is not None,old_fallback=was and not ok,
             main_gen_source=gen_src if ok else 'original' if was else '',main_share_source='' if isg else 'WAW3' if ok else 'original' if was else '',
             main_gen_year=used_g_y,main_share_year=used_c_y,year_gap_share_minus_generation=used_c_y-used_g_y if used_g_y and used_c_y else None,cross_year=is_cross,
             main_generation_t=gen_t if ok else oldg['old_t'] if was else None,main_fraction=None if isg else raw if ok else onew if was else None,
             using_original_mass_with_new_fraction=mixed,derived_tonnes=not isg and new_t is not None,main_date_qualified=uncertain,gen_estimate_flag=gen_approx if ok else None,
             main_source_year_unknown=(new_t is not None and (not used_g_y or (not isg and not used_c_y))),strict_t=strict_t,strict_adopted=strict_ok,
             strict_reason=sreason,strict_train=strict_t is not None,strict_old_retained=not strict_ok and was,
             strict_gen_year=used_g_y if strict_ok else ogy if was else None,strict_share_year=used_c_y if strict_ok else ocy if was else None,
             involves_2020_21_gen=pandemic_g,involves_2020_21_share=pandemic_c or (span and ok),covid_excluded=bool(pandemic and new_t is not None),no2020_21_t=cov_t,no2020_21_train=cov_t is not None,
             fold=h['fold'],cv_scored_verified=ok and not uncertain,cv_scored_recent_same=bool(ok and not uncertain and (isg or not is_cross) and used_g_y>=2020),
             same_members80=h['split']=='train',source_note=' '.join(r['w3_notes']),source_method=' '.join(r['w3_method']),source_reference=' '.join(r['w3_sources']))
            results.append(result)
    return results
