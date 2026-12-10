# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Hourly climate -> typical/extreme years -> EPW. Inputs use local standard interval starts."""
from dataclasses import dataclass
from pathlib import Path
import csv, json
import numpy as np
import pandas as pd

REQUIRED = ['temp_air','temp_dew','relative_humidity','pressure','wind_speed','wind_direction','ghi','dni','dhi','infrared']
@dataclass
class Site:
    name: str
    latitude: float
    longitude: float
    timezone: float
    elevation: float
    country: str = 'Unknown'
    source: str = 'EDH research workflow'
    def validate(self):
        if not (-90 <= self.latitude <= 90 and -180 <= self.longitude <= 180 and -12 <= self.timezone <= 14):
            raise ValueError('Invalid site coordinates/timezone')
        if not all(np.isfinite([self.latitude,self.longitude,self.timezone,self.elevation])):
            raise ValueError('Non-finite site metadata')

def normalize_time(frame, timezone, stamp='start'):
    """UTC-aware index only; output fixed-offset local STANDARD time, naive.
    All columns must describe the SAME hourly interval. stamp=end shifts -1h.
    No resampling/interpolation: sub-hour offsets unsupported.
    """
    if stamp not in ('start','end'): raise ValueError('stamp must be start or end')
    if timezone != int(timezone): raise ValueError('Fractional timezones require explicit resampling, unsupported')
    out=frame.copy(); idx=pd.DatetimeIndex(out.index)
    if idx.tz is None: raise ValueError('Input timestamps must have explicit timezone')
    idx=idx.tz_convert('UTC').tz_localize(None)+pd.Timedelta(hours=timezone)
    if stamp=='end': idx=idx-pd.Timedelta(hours=1)
    out.index=idx
    return out.sort_index()

def from_mapping(frame, mapping, units):
    """Explicit mapping canonical->source. No inferred EDH names or units.
    units keys canonical. T: K/degC; pressure: Pa/hPa; radiation: W/m2,
    J/m2 (ONE hour accumulation), Wh/m2; speed m/s, RH %, direction deg.
    """
    out=pd.DataFrame(index=frame.index)
    for key in REQUIRED:
        if key not in mapping or key not in units: raise ValueError('Missing mapping/unit: '+key)
        a=pd.to_numeric(frame[mapping[key]],errors='raise').astype(float)
        u=units[key]
        if key in ('temp_air','temp_dew'):
            if u not in ('K','degC'): raise ValueError('Temperature unit')
            if u=='K': a=a-273.15
        elif key=='pressure':
            if u not in ('Pa','hPa'): raise ValueError('Pressure unit')
            if u=='hPa': a=a*100
        elif key in ('ghi','dni','dhi','infrared'):
            if u not in ('W/m2','J/m2','Wh/m2'): raise ValueError('Radiation unit')
            if u=='J/m2': a=a/3600
        elif u != {'wind_speed':'m/s','wind_direction':'deg','relative_humidity':'%'}[key]:
            raise ValueError('Unit: '+key)
        out[key]=a
    return out

def validate(frame):
    idx=pd.DatetimeIndex(frame.index)
    if idx.tz is not None: raise ValueError('Use naive local STANDARD time')
    if idx.has_duplicates or not idx.is_monotonic_increasing: raise ValueError('Duplicated/unsorted timestamps')
    if len(idx)==0 or (idx.minute!=0).any() or (idx.second!=0).any() or (idx.microsecond!=0).any(): raise ValueError('Hourly interval starts required')
    missing=set(REQUIRED)-set(frame.columns)
    if missing: raise ValueError('Missing columns: '+str(missing))
    a=frame[REQUIRED].to_numpy(float)
    if not np.isfinite(a).all(): raise ValueError('Missing/infinite data; no silent filling')
    limits={'temp_air':(-70,70),'temp_dew':(-70,70),'relative_humidity':(0,100),'pressure':(31000,120000),'wind_speed':(0,40),'wind_direction':(0,360),'ghi':(0,2000),'dni':(0,2000),'dhi':(0,2000),'infrared':(0,1500)}
    for k,(lo,hi) in limits.items():
        if not frame[k].between(lo,hi).all(): raise ValueError('Out of supported range: '+k)
    if (frame.temp_dew>frame.temp_air+0.1).any(): raise ValueError('Dew point exceeds dry bulb')
    if (frame.dhi>frame.ghi+10).any(): raise ValueError('DHI exceeds GHI')
    return True

def complete_years(frame):
    validate(frame)
    result=[]
    for y,g in frame.groupby(frame.index.year):
        expected=pd.date_range(f'{y}-01-01',f'{y+1}-01-01',freq='h',inclusive='left')
        if g.index.equals(expected): result.append(int(y))
    if not result: raise ValueError('No complete calendar year in local standard time')
    return result

def _noleap(g): return g.loc[~((g.index.month==2)&(g.index.day==29))]
def _reindex(g):
    out=_noleap(g).copy()
    out['source_timestamp']=out.index.astype(str)
    out.index=pd.date_range('2001-01-01',periods=8760,freq='h')
    return out

def typical_year(frame, weights=None, min_years=10):
    """Simplified weighted FS selection; NOT certified ISO/Sandia TMY.
    Daily mean T/RH and daily summed GHI. Complete years only.
    No persistence filter or smoothing; month-boundary jumps reported.
    """
    years=complete_years(frame)
    if len(years)<min_years: raise ValueError(f'Need {min_years} complete years, got {len(years)}')
    weights=weights or {'temp_air':1/3,'relative_humidity':1/3,'ghi':1/3}
    if not set(weights)<= {'temp_air','relative_humidity','ghi','wind_speed'} or any(v<0 for v in weights.values()) or sum(weights.values())<=0:
        raise ValueError('Invalid FS weights')
    f=_noleap(frame.loc[frame.index.year.isin(years)])
    daily=f[list(weights)].resample('D').mean().dropna()
    if 'ghi' in weights: daily['ghi']=f.ghi.resample('D').sum(min_count=24).reindex(daily.index)
    scores=[]; selected=[]; parts=[]
    for m in range(1,13):
        pool=daily.loc[daily.index.month==m]
        for y in years:
            candidate=pool.loc[pool.index.year==y]
            score=0.
            for v,w in weights.items():
                x=np.sort(candidate[v].to_numpy()); ref=np.sort(pool[v].to_numpy())
                fs=np.mean(np.abs(np.arange(1,len(x)+1)/len(x)-np.searchsorted(ref,x,side='right')/len(ref)))
                score+=w*fs/sum(weights.values())
            scores.append({'month':m,'year':y,'fs_score':float(score)})
        best=min([s for s in scores if s['month']==m],key=lambda s:(s['fs_score'],s['year']))
        selected.append(best)
        parts.append(f.loc[(f.index.month==m)&(f.index.year==best['year'])])
    out=pd.concat(parts).copy(); out['source_timestamp']=out.index.astype(str)
    out.index=pd.date_range('2001-01-01',periods=8760,freq='h')
    joins=[]
    for i in np.where((out.index.day==1)&(out.index.hour==0))[0][1:]:
        joins.append({'month':int(out.index[i].month),'temperature_jump_C':float(out.temp_air.iloc[i]-out.temp_air.iloc[i-1])})
    joins.append({'month':1,'temperature_jump_C':float(out.temp_air.iloc[0]-out.temp_air.iloc[-1])})
    return out, {'method':'simplified weighted FS; no persistence filtering or smoothing','years':years,'selected_months':selected,'scores':scores,'boundary_jumps':joins}

def extreme_year(frame, mode='hot', metric=None, base=None):
    """Select ONE intact actual year (minus leap day); not return-period weather.
    Metrics: CDD/HDD (daily means), peak_72h (rolling mean), annual_mean.
    """
    if mode not in ('hot','cold'): raise ValueError('mode hot/cold')
    metric=metric or ('CDD' if mode=='hot' else 'HDD')
    if metric not in ('CDD','HDD','peak_72h','annual_mean'): raise ValueError('Invalid metric')
    if base is None: base=26. if metric=='CDD' else 18.
    years=complete_years(frame); scores=[]
    for y in years:
        g=frame.loc[frame.index.year==y]; t=g.temp_air
        if metric in ('CDD','HDD'):
            daily=t.resample('D').mean()
            value=(daily-base).clip(lower=0).sum() if metric=='CDD' else (base-daily).clip(lower=0).sum()
        elif metric=='peak_72h': value=t.rolling(72,min_periods=72).mean().max() if mode=='hot' else t.rolling(72,min_periods=72).mean().min()
        else: value=t.mean()
        scores.append({'year':y,'score':float(value)})
    ascending=(mode=='cold' and metric in ('annual_mean','peak_72h'))
    best=sorted(scores,key=lambda s:(s['score'] if ascending else -s['score'],s['year']))[0]
    out=_reindex(frame.loc[frame.index.year==best['year']])
    return out, {'method':'whole-year selection; not a return-period estimate','mode':mode,'metric':metric,'base_C':base if metric in ('CDD','HDD') else None,'selected_year':best['year'],'ranking':scores,'leap_day_removed':True}

def solar_cosine(index, site):
    """Approximate solar position at midpoint of each local-standard hour."""
    t=pd.DatetimeIndex(index)+pd.Timedelta(minutes=30)
    gamma=2*np.pi/365*(t.dayofyear.to_numpy()-1+(t.hour.to_numpy()-12+t.minute.to_numpy()/60)/24)
    eq=229.18*(.000075+.001868*np.cos(gamma)-.032077*np.sin(gamma)-.014615*np.cos(2*gamma)-.040849*np.sin(2*gamma))
    dec=.006918-.399912*np.cos(gamma)+.070257*np.sin(gamma)-.006758*np.cos(2*gamma)+.000907*np.sin(2*gamma)-.002697*np.cos(3*gamma)+.00148*np.sin(3*gamma)
    minutes=t.hour.to_numpy()*60+t.minute.to_numpy()+eq+4*site.longitude-60*site.timezone
    ha=np.deg2rad(minutes/4-180); lat=np.deg2rad(site.latitude)
    return np.maximum(0,np.sin(lat)*np.sin(dec)+np.cos(lat)*np.cos(dec)*np.cos(ha))

def export_epw(frame, site, path, provenance=None, radiation_tolerance=100):
    site.validate(); validate(frame)
    expected=pd.date_range('2001-01-01',periods=8760,freq='h')
    if not frame.index.equals(expected): raise ValueError('Use typical_year/extreme_year output (reference year 2001)')
    cosz=solar_cosine(frame.index,site)
    residual=frame.ghi.to_numpy()-frame.dhi.to_numpy()-frame.dni.to_numpy()*cosz
    qa={'radiation_closure_p95_W_m2':float(np.quantile(np.abs(residual),.95)), 'radiation_closure_max_W_m2':float(np.max(np.abs(residual))), 'midpoint_solar_geometry':True}
    if qa['radiation_closure_p95_W_m2']>radiation_tolerance: raise ValueError('Radiation closure QA failed: '+str(qa))
    if ((cosz==0)&(frame.ghi.to_numpy()>50)).sum()>24: raise ValueError('Night-time radiation: check time alignment')
    header=[['LOCATION',site.name,'',site.country,site.source,'000000',site.latitude,site.longitude,site.timezone,site.elevation],
      ['DESIGN CONDITIONS',0],['TYPICAL/EXTREME PERIODS',0],['GROUND TEMPERATURES',0],
      ['HOLIDAYS/DAYLIGHT SAVINGS','No',0,0,0],
      ['COMMENTS 1','Research weather; no design days; inspect JSON QA and provenance'],
      ['COMMENTS 2','Local standard interval starts converted to EPW hour-ending; unavailable optional fields use EPW missing codes'],
      ['DATA PERIODS',1,1,'Data','Monday','1/1','12/31']]
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as fh:
        writer=csv.writer(fh);writer.writerows(header)
        for t,r in frame.iterrows():
            # 35 EPW fields; one-hour W/m2 averages numerically equal Wh/m2.
            # Optional-field missing codes follow the EnergyPlus EPW data dictionary (N10-N34).
            row=[2001,t.month,t.day,t.hour+1,60,'?'*29,
                 round(r.temp_air,3),round(r.temp_dew,3),round(r.relative_humidity,2),round(r.pressure,1),
                 9999,9999,round(r.infrared,3),round(r.ghi,3),round(r.dni,3),round(r.dhi,3),
                 999999,999999,999999,9999,round(r.wind_direction,2),round(r.wind_speed,3),
                 99,99,9999,99999,9,999999999,999,'.999',999,99,999,999,99]
            writer.writerow(row)
    details={'site':site.__dict__,'qa':qa,'provenance':provenance or {},'optional_missing':['extraterrestrial radiation','illuminance','cloud cover','visibility','weather codes','water/snow/albedo/precipitation'],'status':'Not validated with EnergyPlus or real EDH data'}
    path.with_suffix('.json').write_text(json.dumps(details,indent=2),encoding='utf-8')
    if 'source_timestamp' in frame:
        frame[['source_timestamp']].to_csv(path.with_suffix('.sources.csv'),index_label='local_reference_interval_start')
    return details
