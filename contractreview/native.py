"""Independent checks of published Ploeg Eq.(8)/(17), not road-test replication."""
import numpy as np
from scipy.integrate import solve_ivp

def validate():
    omega=np.geomspace(1e-5,1e3,20000);s=1j*omega;h=.7;tau=.1;kp=.2;kd=.7
    G=1/(s*s*(tau*s+1));K=kp+kd*s
    gamma=(1+G*K)/((1+h*s)*(1+G*K))
    residual=float(np.max(abs(gamma-1/(1+h*s))))
    delays={str(delay):float(np.max(abs((np.exp(-delay*s)+G*K)/((1+h*s)*(1+G*K))))) for delay in [0.,.15,.3]}
    def rhs(t,x):
        lead_u=.3*np.sin(.6*t)
        out=np.zeros_like(x);out[:3]=[x[1],x[2],(lead_u-x[2])/tau]
        for i in range(1,3):
            k=3+4*(i-1);pred_x=x[0] if i==1 else x[k-4];pred_v=x[1] if i==1 else x[k-3]
            pred_u=lead_u if i==1 else x[k-1]
            pos,v,a,u=x[k:k+4];e=pred_x-pos-2-h*v;ed=pred_v-v-h*a
            out[k:k+4]=[v,a,(u-a)/tau,(pred_u+kp*e+kd*ed-u)/h]
        return out
    initial=[0.,20.,0.,-(2+h*20),20.,0.,0.,-2*(2+h*20),20.,0.,0.]
    sol=solve_ivp(rhs,[0,20],initial,max_step=.01,rtol=1e-8,atol=1e-10)
    errors=np.vstack([sol.y[0]-sol.y[3]-2-h*sol.y[4],sol.y[3]-sol.y[7]-2-h*sol.y[8]])
    if np.max(abs(errors))>1e-6:raise RuntimeError('Native ideal gap identity failed')
    if residual>1e-12 or not sol.success:raise RuntimeError('Native Ploeg check failed')
    return dict(source='Ploeg et al. ITSC 2011 Eq.(8),(17); DOI 10.1109/ITSC.2011.6082981',
        ideal_frequency_identity_residual=residual,sampled_frequency_maxima=delays,
        native_max_spacing_error_m=float(np.max(abs(errors))),native_ode_finite=bool(np.all(np.isfinite(sol.y))),
        scope='Equation/ideal-frequency check; no reproduction of measured delays, road tests or guarantee transfer to lag-varying shielded replay')

