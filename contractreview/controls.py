"""Published Ploeg kernel plus a transparent constrained linear MPC reference.

Ploeg et al., ITSC 2011, Eq. (8), kdd=0, kp=.2, kd=.7;
DOI 10.1109/ITSC.2011.6082981. The lagged, clipped, noisy changing-headway
experiment is explicitly an adaptation, not reproduction of their road test.
The MPC is our stated reference QP, not a reproduction of Zhang et al. 2023.
"""
from dataclasses import dataclass,fields
from functools import lru_cache
import numpy as np
from scipy.linalg import expm
from contractcheck.controls import Policy as FairPolicy,Model as FairModel,policy_for as old_policy

@dataclass(frozen=True)
class Model(FairModel):
    horizon_s:float=50.
    tx_power_dbm:float=23.
    interferer_power_dbm:float=23.
    k_mode:str='fixed'
    k_std_db:float=3.
    k_period_correlation:float=.95
    trace_episodes:int=0
    trace_interval_s:float=.05
    sine_amplitude:float=.3
    sine_frequency:float=.1
    data_namespace:str='review-confirmation-v1'
    def __post_init__(self):
        values=[self.tx_power_dbm,self.interferer_power_dbm,self.k_std_db,self.rician_k_db,self.trace_interval_s]
        if not all(np.isfinite(x) for x in values) or self.k_mode not in {'fixed','varying'} or self.k_std_db<0 or not 0<=self.k_period_correlation<1 or self.trace_interval_s<=0 or self.trace_episodes<0:
            raise ValueError('Invalid review channel/trace settings')


@dataclass(frozen=True)
class Policy(FairPolicy):
    ploeg_kp:float=.2
    ploeg_kd:float=.7
    mpc_spacing_weight:float=4.
    mpc_horizon:int=10
    mpc_dt:float=.2
    mpc_replan_s:float=.2
    def check(self):
        data={f.name:getattr(self,f.name) for f in fields(FairPolicy)}
        if self.controller in {'ploeg','mpc'}:data['controller']='hold'
        FairPolicy(**data).check()
        if self.mpc_horizon<2 or self.mpc_dt<=0 or self.mpc_replan_s<=0:raise ValueError('Invalid MPC horizon/clock')

METHODS=('hold','radar','fused','idm_equilibrium','ccc','cbf_separate','ploeg','mpc')
def policy_for(name,tune):
    if name not in METHODS:raise ValueError(name)
    base=old_policy('hold' if name in {'ploeg','mpc'} else name,tune)
    data={f.name:getattr(base,f.name) for f in fields(FairPolicy)}
    if name in {'ploeg','mpc'}:data['controller']=name
    return Policy(**data,ploeg_kp=[.15,.2,.3,.4][tune],ploeg_kd=[.55,.7,.9,1.1][tune],mpc_spacing_weight=[1.,4.,9.,16.][tune])

def ploeg_command(previous,predecessor,error,error_rate,h,dt,kp=.2,kd=.7):
    # Exact ZOH solution of Eq.(8) with kdd=0 and frozen current observations.
    target=predecessor+kp*error+kd*error_rate
    return target+(previous-target)*np.exp(-dt/h)

@lru_cache(maxsize=8)
def prediction(horizon,dt,tau):
    # State [clearance, own speed, predecessor speed, own acceleration].
    A=np.array([[0,-1,1,0],[0,0,0,1],[0,0,0,0],[0,0,0,-1/tau]],float)
    B=np.array([[0],[0],[0],[1/tau]],float);E=np.array([[0],[0],[1],[0]],float)
    aug=np.zeros((6,6));aug[:4,:4]=A;aug[:4,4:5]=B;aug[:4,5:6]=E
    disc=expm(aug*dt);Ad=disc[:4,:4];Bd=disc[:4,4];Ed=disc[:4,5]
    S=[];T=[];W=[]
    for k in range(1,horizon+1):
        S.append(np.linalg.matrix_power(Ad,k));row=np.zeros((4,horizon))
        for j in range(k):row[:,j]=np.linalg.matrix_power(Ad,k-j-1)@Bd
        T.append(row);W.append(sum((np.linalg.matrix_power(Ad,j)@Ed for j in range(k)),np.zeros(4)))
    return np.asarray(S),np.asarray(T),np.asarray(W)

class MPC:
    """Batched convex QP solved by ADMM; explicit residual/fallback accounting.

    min sum 4*spacing_error^2 + relative_speed^2 + .05*u^2 + .2*du^2
    subject to acceleration-command and nominal jerk limits. The common shield
    remains the separate clearance mechanism. No hard robust-MPC claim is made.
    """
    def __init__(self,shape,policy):
        self.shape=shape;self.p=policy;self.cached=np.zeros(shape);self.calls=0;self.fallbacks=0;self.max_residual=0.;self.wall_s=0.;self.polish_solves=0.
    def command(self,distance,velocity,pred_velocity,own_a,pred_a,headway,previous,future_headway=None):
        import time
        start=time.perf_counter();p=self.p;H=p.mpc_horizon
        x=np.stack([distance,velocity,pred_velocity,own_a],axis=-1).reshape(-1,4)
        h=np.asarray(headway).reshape(-1);prior=np.asarray(previous).reshape(-1);ap=np.asarray(pred_a).reshape(-1)
        S,T,W=prediction(H,p.mpc_dt,.35)
        free=np.einsum('kij,bj->bki',S,x)+W[None,:,:]*ap[:,None,None]
        # Freeze current headway in each horizon; feedback replans at the stated clock.
        hs=np.broadcast_to(h[:,None],(len(h),H)) if future_headway is None else np.asarray(future_headway).reshape(len(h),H)
        C=np.stack([np.ones_like(hs),-hs,np.zeros_like(hs),np.zeros_like(hs)],axis=-1)
        V=np.array([0.,-1.,1.,0.]);G=np.einsum('bki,kij->bkj',C,T);e=np.einsum('bki,bki->bk',C,free)-2
        J=np.einsum('i,kij->kj',V,T);dv=np.einsum('i,bki->bk',V,free)
        D=np.eye(H)-np.eye(H,k=-1);b=np.zeros((len(h),H));b[:,0]=prior
        P=2*(p.mpc_spacing_weight*np.einsum('bki,bkj->bij',G,G)+J.T@J+.05*np.eye(H)+.2*(D.T@D))
        q=2*(p.mpc_spacing_weight*np.einsum('bki,bk->bi',G,e)+dv@J-.2*b@D)
        A=np.vstack([np.eye(H),D]);rho=1.
        inv=np.linalg.inv(P+rho*(A.T@A));u=np.broadcast_to(prior[:,None],(len(h),H)).copy();z=u@A.T;y=np.zeros_like(z)
        delta=p.comfort_jerk*p.mpc_dt
        low=np.hstack([np.full((len(h),H),-6.),np.full((len(h),H),-delta)]);high=np.hstack([np.full((len(h),H),2.),np.full((len(h),H),delta)])
        low[:,H]+=prior;high[:,H]+=prior
        previous_z=z.copy();primal=dual=np.full(len(h),np.inf)
        for iteration in range(400):
            u=np.einsum('bij,bj->bi',inv,-q+rho*((z-y)@A));az=u@A.T
            previous_z=z;z=np.clip(az+y,low,high);y+=az-z
            primal=np.max(abs(az-z),axis=1);dual=np.max(abs(rho*(z-previous_z)@A),axis=1)
            if np.max(primal)<1e-4 and np.max(dual)<1e-4:break
        ok=(primal<1e-3)&(dual<1e-3)&np.all(np.isfinite(u),axis=1)
        # Independently solve difficult QPs with SciPy's constrained optimizer.
        # Any residual failure is retained as an explicit hold-command fallback.
        from scipy.optimize import minimize,LinearConstraint,Bounds
        for i in np.flatnonzero(~ok):
            self.polish_solves+=1
            fit=minimize(lambda v: .5*v@P[i]@v+q[i]@v,np.full(H,prior[i]),jac=lambda v:P[i]@v+q[i],
                method='SLSQP',bounds=Bounds(-6*np.ones(H),2*np.ones(H)),
                constraints=LinearConstraint(D,low[i,H:],high[i,H:]),options={'ftol':1e-9,'maxiter':200})
            violation=max(float(np.max(np.maximum(low[i]-A@fit.x,0))),float(np.max(np.maximum(A@fit.x-high[i],0))))
            if fit.success and np.all(np.isfinite(fit.x)) and violation<1e-6:u[i]=fit.x;ok[i]=True
        # A failure is visible and falls back to the previous physical command.
        answer=np.where(ok,np.clip(u[:,0],np.maximum(-6,prior-delta),np.minimum(2,prior+delta)),prior)
        self.calls+=len(h);self.fallbacks+=int((~ok).sum());self.max_residual=max(self.max_residual,float(max(primal.max(),dual.max())));self.wall_s+=time.perf_counter()-start
        return answer.reshape(self.shape)
