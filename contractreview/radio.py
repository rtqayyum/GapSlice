"""Declared correlated radio sensitivity model, not a measured/full NR stack."""
import numpy as np
from contractlab.simulator import repeat_factor

class Channel:
    def __init__(self,profile,environment,model,episodes,generator):
        self.p=profile;self.e=environment;self.m=model;self.r=episodes
        self.fade=generator('fading');self.decode=generator('decoding');self.k_rng=generator('k_factor')
        self.factor=repeat_factor(profile,environment);self.z=np.zeros((episodes,profile.n_trucks-1,4),complex)
        self.k_state=self.k_rng.standard_normal(self.z.shape[:2]);self.calls=0

    def step(self,distance,shadow,grant,decoder):
        r,links=self.z.shape[:2];rho=self.e.cross_link_correlation
        common=self.fade.standard_normal((r,1,4))+1j*self.fade.standard_normal((r,1,4))
        individual=self.fade.standard_normal((r,links,4))+1j*self.fade.standard_normal((r,links,4))
        innovation=(np.sqrt(rho)*common+np.sqrt(1-rho)*individual)/np.sqrt(2)
        innovation=np.einsum('rlk,ljk->rlj',innovation,self.factor)
        ar=self.e.period_correlation
        self.z=innovation if self.calls==0 else ar*self.z+np.sqrt(1-ar*ar)*innovation
        if self.m.k_mode=='varying' and self.calls:
            self.k_state=self.m.k_period_correlation*self.k_state+np.sqrt(1-self.m.k_period_correlation**2)*self.k_rng.standard_normal((r,links))
        kd=np.clip(self.m.rician_k_db+self.m.k_std_db*self.k_state,-10.,20.) if self.m.k_mode=='varying' else np.full((r,links),self.m.rician_k_db)
        rice=10**(kd/10)
        fading=np.abs(np.sqrt(rice/(rice+1))[:,:,None]+self.z/np.sqrt(rice+1)[:,:,None])**2
        wanted=self.m.tx_power_dbm-(32.4+20*np.log10(np.maximum(distance,.1))+20*np.log10(5.9))-shadow
        interference=2*10**((self.m.interferer_power_dbm-(32.4+20*np.log10(300)+20*np.log10(5.9))+self.e.interference_shift_db)/10)
        noise=10**((-174+10*np.log10(self.p.prbs*12*30e3)+9)/10)
        sinr=10**(wanted[:,:,None]/10)*fading/(interference+noise)
        probability=decoder(sinr,grant) if self.m.radio_mode=='coded_lookup' else np.zeros_like(sinr)
        success=self.decode.random((r,links,4))>=probability
        if self.m.radio_mode=='perfect':success[:]=True
        if self.m.radio_mode=='absent':success[:]=False
        self.calls+=1
        return success[:,:,:self.p.copies],dict(k_db_min=float(kd.min()),k_db_max=float(kd.max()),sinr_db_mean=float(np.mean(10*np.log10(np.maximum(sinr,1e-30)))))
