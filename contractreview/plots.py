"""All plots preserve negative results and distinguish test from diagnostics."""
import json
from pathlib import Path
import numpy as np

def generate(study,rows,contrasts):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    study=Path(study);out=study/'figures';out.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size':8,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    def save(fig,name):
        fig.savefig(out/(name+'.pdf'),bbox_inches='tight');fig.savefig(out/(name+'.png'),dpi=180,bbox_inches='tight');plt.close(fig)
    # Reproducible first declared trace per group, not a selected successful path.
    for stage in ['test','diagnostics']:
        m=json.loads((study/stage/'manifest.json').read_text())
        kept=0
        for t in m['tasks']:
            if t['offset']!=0:continue
            g=m['groups'][t['group']];p=study/stage/'results'/f"{t['id']}.json";c=json.loads(p.read_text())
            if not c.get('trace'):continue
            if stage=='test' and not (g['n']==5 and g['target']==.9 and g['context']=='sensor_uncertain'):continue
            if kept>=32:break
            with np.load(p.parent/c['trace']) as z:
                fig,axes=plt.subplots(2,2,figsize=(7.1,4.3));time=z['time_s']
                for ax,key,label in zip(axes.flat,['clearance_m','tracking_error_m','velocity_mps','acceleration_mps2'],['Clearance (m)','Spacing error (m)','Speed (m/s)','Acceleration (m/s²)']):
                    data=z[key]
                    if data.ndim==3:data=data[:,0,:]
                    ax.plot(time,data,lw=.9);ax.set_xlabel('Time (s)');ax.set_ylabel(label);ax.grid(alpha=.15)
                fig.suptitle(f"{stage}: {g['name']} / {g['radio']} / {g.get('family','main')} / first declared episode",fontsize=9)
                fig.tight_layout();save(fig,stage+'-trace-'+t['group']);kept+=1
    # Every preselected tuning in the focus cell is shown; test data choose none.
    for ref in ['governed','prescribed']:
        fig,axes=plt.subplots(1,2,figsize=(7.1,2.7));groups={}
        for r in rows:
            if r['n']!=5 or r['target']!=.9 or r['context']!='sensor_uncertain' or r['reference']!=ref or not r['event'].startswith('deadline') or r['controller'] not in {'hold','ploeg','mpc'} or r['radio']=='perfect':continue
            groups.setdefault(r['id'].split('/')[0],[]).append(r)
        for gid,rr in sorted(groups.items()):
            rr=sorted(rr,key=lambda x:int(x['event'].removeprefix('deadline')));x=[int(r['event'].removeprefix('deadline')) for r in rr]
            label=rr[0]['controller']+'/'+rr[0]['radio']+'/'+gid[:4]
            axes[0].plot(x,[100*r['test_rate'] for r in rr],'o-',ms=3,label=label)
            axes[1].plot(x,[r['test_successful_reward'] for r in rr],'o-',ms=3,label=label)
        axes[0].set_ylabel('Held-out deadline-event failures (%)');axes[1].set_ylabel('Held-out successful headway reduction (s)')
        for ax in axes:ax.set_xlabel('Budget after request (s)')
        if groups:axes[1].legend(fontsize=5,loc='center left',bbox_to_anchor=(1, .5))
        fig.suptitle('All preselected focus-cell policies: '+ref,fontsize=9);fig.tight_layout();save(fig,'deadline-service-curves-'+ref)
    diagnostic=json.loads((study/'diagnostics/manifest.json').read_text());by={}
    for t in diagnostic['tasks']:
        c=json.loads((study/'diagnostics/results'/f"{t['id']}.json").read_text());g=diagnostic['groups'][t['group']]
        d=by.setdefault(t['group'],dict(group=g,episodes=0,failures=0,clearance=0,initial_uncertified=0))
        for key in ['episodes','failures','clearance','initial_uncertified']:d[key]+=c['result'][key]
    (study/'diagnostic_summary.json').write_text(json.dumps(list(by.values()),indent=2))
    for family,axis in [('power','tx_power_dbm'),('k_fixed','rician_k_db'),('k_varying','k_std_db'),('coherence_time','coherence_s'),('coherence_bandwidth','coherence_prbs')]:
        fig,ax=plt.subplots(figsize=(4,2.7));series={}
        for row in by.values():
            g=row['group']
            if g['family']!=family:continue
            series.setdefault((g['name'],g['tune']),[]).append((g['changes'][axis],row['failures']/row['episodes']))
        for key,points in sorted(series.items()):
            points=sorted(points);ax.plot([p[0] for p in points],[100*p[1] for p in points],'o-',label=f'{key[0]} tuning {key[1]}')
        ax.set_xlabel(axis);ax.set_ylabel('Combined diagnostic violations (%)');ax.set_title('One-factor synthetic sensitivity');
        if series:ax.legend(fontsize=6)
        save(fig,'sensitivity-'+family)
    wave=[]
    for gid,row in by.items():
        if row['group']['family']!='fixed_gap_sine':continue
        values=[]
        for t in diagnostic['tasks']:
            if t['group']!=gid:continue
            c=json.loads((study/'diagnostics/results'/f"{t['id']}.json").read_text())
            with np.load(study/'diagnostics/results'/c['raw']) as z:values.extend(z['acceleration_l2_link_gain'].tolist())
        v=np.asarray(values)
        wave.append(dict(group=row['group'],episodes=row['episodes'],initial_uncertified=row['initial_uncertified'],median_link_gain=np.median(v,axis=0).tolist(),maximum_link_gain=np.max(v,axis=0).tolist(),scope='Finite-horizon fixed-gap wave response; not a nonlinear string-stability certificate'))
    (study/'wave_response.json').write_text(json.dumps(wave,indent=2))
    fig,ax=plt.subplots(figsize=(4,2.7));series={}
    for row in wave:
        g=row['group'];series.setdefault((g['name'],g['radio']),[]).append((g['changes']['sine_frequency'],max(row['median_link_gain'])))
    for key,points in series.items():
        points=sorted(points);ax.plot([r[0] for r in points],[r[1] for r in points],'o-',label='/'.join(key))
    ax.axhline(1,color='gray',ls=':');ax.set_xlabel('Leader sine frequency (Hz)');ax.set_ylabel('Largest median adjacent-link L2 ratio')
    if series:ax.legend(fontsize=6)
    save(fig,'fixed-gap-disturbance-response')
    scaling=json.loads((study/'allocation_scaling.json').read_text());fig,axes=plt.subplots(1,2,figsize=(7.1,2.6))
    for menu in ['coarse','medium','fine']:
        data=[r for r in scaling if r['scenario']['menu']==menu];loads=sorted({r['scenario']['load'] for r in data})
        axes[0].plot(loads,[np.mean([r['methods']['union']['wall_s'] for r in data if r['scenario']['load']==n]) for n in loads],'o-',label=menu)
        axes[1].plot(loads,[np.mean([r['methods']['union']['benefit_microseconds']/1e6 for r in data if r['scenario']['load']==n]) for n in loads],'o-',label=menu)
    axes[0].set_ylabel('Union allocation wall time (s)');axes[1].set_ylabel('Calibration lower-value objective (s)')
    for ax in axes:ax.set_xlabel('Requested tenants');ax.legend(fontsize=6)
    fig.tight_layout();save(fig,'menu-and-runtime-scaling')
