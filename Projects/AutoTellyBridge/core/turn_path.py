"""Python port of DanielAtiasYT/speed-telly core TurnPath (GPL-3.0-only).

Coordinates use the upstream 400 samples/game-tick convention. This is pure
math only: it does not schedule Windows input or observe Minecraft.
"""
from __future__ import annotations
import math

SAMPLES_PER_TICK = 400
MAX_SAMPLED_SWEEP = 178.0
TO_FORWARD = (
    (0,.008,.048,.150,.335,.559,.831,.974,1),
    (0,.016,.059,.173,.351,.573,.805,.935,1),
    (0,.042,.126,.281,.473,.695,.910,.994,1),
)
TO_BLOCKS = (
    (0,.006,.079,.232,.514,.729,.921,.989,1),
    (0,.027,.128,.255,.523,.772,.933,.993,1),
    (0,.040,.149,.389,.617,.823,.960,.998,1),
)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _smooth_segment(t, distance, v0, v1):
    u = 1 - t
    return (distance*t*t*t*(10 + t*(6*t - 15))
            + v0*t*u*u*u*(1+3*t) - v1*u*t*t*t*(1+3*u))


def _ramped_travel(t, ramp):
    area = 1 - ramp
    edge = min(t, 1-t)
    if edge < ramp:
        distance = (edge - ramp/math.pi*math.sin(math.pi*edge/ramp))/(2*area)
        return distance if t < .5 else 1-distance
    return (t-ramp/2)/area


class TurnPath:
    """Integrated angular speed path, matching upstream public operations."""
    def __init__(self):
        self.controls=[0.0]*13
        self.work=[0.0]*13
        self.clear()

    def begin(self, sample, duration, from_yaw, from_pitch, to_yaw, to_pitch,
              incoming_yaw_speed=0, peak_time=.65, pitch_bow=0):
        self.rhythm=0.0
        self.opening_pitch_arc=0.0
        self.opening_return=False
        self.pitch_crest_time=0.0
        self.opening_lead=0
        self.sampled_stroke=self.rebound_stroke=False
        self.even_speed=self.sweep_speed=False
        self.carried_yaw_rate=0.0
        self.reversal_span=0.0
        self.time_bias=self.placement_cruise=self.forward_bias=0.0
        self.peak_time=peak_time
        self.pitch_bow=pitch_bow
        rate=max(0.0, incoming_yaw_speed*duration/max(1.0,abs(to_yaw-from_yaw)))
        area=peak_time/2+.05+(.83-peak_time)*.25+.01125
        self.entry_speed=min(.3,rate*area/max(.1,1-rate*peak_time/2))
        self.start=int(sample)
        self.length=max(1,int(duration))
        self.yaw0=float(from_yaw); self.pitch0=float(from_pitch)
        self.yaw_distance=float(to_yaw-from_yaw)
        self.pitch_distance=float(to_pitch-from_pitch)
        self.jump_fraction=self.source_slope=self.source_acceleration=0.0
        self.acceleration_span=self.braking_span=0.0
        self.placement_ramp=.075
        self.opening_pitch_arc=0.0
        self.entry_yaw_rate=self.entry_pitch_rate=self.tangent_length=0.0

    def begin_opening_return(self, sample, duration, from_yaw, from_pitch,
                             to_yaw, to_pitch, line, last_stroke_sample=None, peak=0):
        if last_stroke_sample is None:
            last_stroke_sample=sample
        self.begin(sample,duration,from_yaw,from_pitch,to_yaw,to_pitch)
        if peak>0: self.use_sweep_speed(peak)
        self.opening_return=True
        self.entry_yaw_rate=line.yaw_speed(last_stroke_sample)
        self.entry_pitch_rate=line.pitch(last_stroke_sample)-line.pitch(last_stroke_sample-1)
        self.tangent_length=self.length*.65
        if self.entry_pitch_rate>0:
            self.tangent_length=min(self.tangent_length,(90.0-from_pitch)/self.entry_pitch_rate)
        if self.length>2:
            progress=self._opening_progress(self.start+1)
            tail=self._tangent_weight(self.start+1)-1
            if (abs(self.yaw_distance*progress+self.entry_yaw_rate*tail)>.001 or
                abs(self.pitch_distance*progress+self.entry_pitch_rate*tail)>.001):
                self.opening_lead=1
                self.tangent_length=max(0,self.tangent_length-1)

    def _opening_progress(self,sample):
        t=_clamp((sample-self.start-self.opening_lead)/max(1,self.length-self.opening_lead),0,1)
        t=self._stroke_time(t)
        return self._sweep_progress(t) if self.sweep_speed else t*t*t*(10+t*(6*t-15))

    def _tangent_weight(self,sample):
        if sample<=self.start: return 0.0
        elapsed=sample-self.start-self.opening_lead
        lead=0 if self.opening_lead==0 else 1-self._opening_progress(sample)
        if elapsed<=0 or elapsed>=self.tangent_length: return lead
        t=elapsed/self.tangent_length; left=1-t
        return lead+elapsed*left**3*(1+3*t)

    def yaw_at(self,sample):
        if not self.opening_return:
            yaw_sample=sample
            if 0<self.pitch_crest_time and self.start<sample<self.start+self.length:
                t=(sample-self.start)/self.length
                u=max(0,(3*t-1)/2); bend=u*(1-u)
                yaw_sample+=math.floor(2.58*self.length*bend*bend+0.5)
            progress=self.progress(yaw_sample)
            value=self.yaw(progress)
            if self.carried_yaw_rate==0 or sample<=self.start: return value
            elapsed=sample-self.start
            if self.reversal_span>0:
                u=min(1,elapsed/self.reversal_span)
                offset=self.carried_yaw_rate*self.reversal_span*(u-u**3*(1-.5*u))
                return value+offset*(1-progress)
            t=min(1,elapsed/(SAMPLES_PER_TICK*.4)); left=1-t
            return value+self.carried_yaw_rate*elapsed*left**3*(1+3*t)
        return self.yaw(self._opening_progress(sample))+self.entry_yaw_rate*self._tangent_weight(sample)

    def pass_through_pitch(self,fraction,sight):
        self.pitch_crest_time=float(fraction); self.pitch_crest=float(sight)

    def pitch_at(self,sample):
        if self.pitch_crest_time>0:
            t=_clamp((sample-self.start)/self.length,0,1)
            front=self.pitch_crest-self.pitch0
            back=self.pitch0+self.pitch_distance-self.pitch_crest
            a=front/self.pitch_crest_time; b=back/(1-self.pitch_crest_time)
            tangent=2*a*b/(a+b) if a*b>0 else 0
            if t<=self.pitch_crest_time:
                return self.pitch0+_smooth_segment(t/self.pitch_crest_time,front,0,tangent*self.pitch_crest_time)
            return self.pitch_crest+_smooth_segment((t-self.pitch_crest_time)/(1-self.pitch_crest_time),
                                                    back,tangent*(1-self.pitch_crest_time),0)
        if not self.opening_return: return self.pitch(self.progress(sample))
        t=_clamp((sample-self.start)/self.length,0,1)
        arch=4*t*(1-t)
        return (self.pitch(self._opening_progress(sample))+
                self.entry_pitch_rate*self._tangent_weight(sample)+self.opening_pitch_arc*arch*arch)

    def set_rhythm(self,amount): self.rhythm=_clamp(amount,-.10,.10)
    def _stroke_time(self,t):
        if self.rhythm==0 or t<=0 or t>=1: return t
        u=(2*t if t<.5 else 2*t-1) if self.rebound_stroke else t
        arc=4*u*(1-u)
        return t+self.rhythm*arc**3*(.5 if self.rebound_stroke else 1)

    def set_opening_pitch_arc(self,degrees): self.opening_pitch_arc=float(degrees)
    def clear(self): self.length=0
    def use_even_speed(self,ramp_fraction=.22):
        self.sweep_speed=False; self.ramp_fraction=ramp_fraction; self.even_speed=True
    def use_sweep_speed(self,peak):
        self.peak_time=_clamp(peak,.1,.9); self.sweep_speed=True; self.even_speed=False
    def use_placement_stroke(self,mix,centered):
        self.use_reference_stroke(True,mix)
        if centered:
            shortfall=max(0,1-abs(self.yaw_distance)/176)
            self.placement_ramp+=min(.13,shortfall*(1-self.placement_ramp))

    def use_reference_stroke(self,to_blocks,mix,even_entry=True):
        family=TO_BLOCKS if to_blocks else TO_FORWARD
        mix=_clamp(mix,0,2)
        self.placement_cruise=(.80 if even_entry else .68) if to_blocks else 0
        self.placement_ramp=.075+.015*mix
        first=min(1,int(mix))
        for i in range(9):
            position=family[first][i]+(mix-first)*(family[first+1][i]-family[first][i])
            if to_blocks and even_entry: position=.55*position+.45*i/8
            self.controls[i+2]=position
        self.controls[0]=self.controls[1]=0
        self.controls[11]=self.controls[12]=1
        self.sampled_stroke=True

    def carry_yaw_rate(self,rate): self.carried_yaw_rate=rate
    def round_reversal(self,rate,remaining_yaw):
        if rate*remaining_yaw<=0 or rate*self.yaw_distance>=0: return
        self.carried_yaw_rate=rate
        self.reversal_span=min(SAMPLES_PER_TICK,2*remaining_yaw/rate)
    def set_time_bias(self,bias): self.time_bias=bias
    def continue_reference_stroke(self,rate,acceleration=0):
        if not self.sampled_stroke or self.yaw_distance==0: return
        degree=12
        tangent=_clamp(rate*self.length/self.yaw_distance,0,1)
        accel=_clamp(acceleration*self.length*self.length/self.yaw_distance,0,2)
        self.controls[1]=tangent/degree
        step=self.controls[1]+accel/(degree*(degree-1))
        self.controls[2]=self.controls[1]+step
        for i in range(3,13):
            self.controls[i]=max(self.controls[i],self.controls[i-1]+(step if i<=degree//2 else 0))

    def use_rebound_stroke(self,at_jump,incoming_rate=0,incoming_acceleration=0,stroke_mix=1,flowing=False):
        self.jump_fraction=at_jump
        self.source_slope=min((1 if flowing else .5)*at_jump,max(0,incoming_rate*.5))
        self.source_acceleration=min(at_jump,max(0,incoming_acceleration*.25))
        self.acceleration_span=.30+.065*stroke_mix
        self.braking_span=.22-.030*stroke_mix
        if flowing:
            self.acceleration_span*=.55; self.braking_span*=1.35
        self.rebound_stroke=True

    def _before_impulse(self,t,end_speed):
        curvature=self.source_acceleration*self.acceleration_span**2/12
        peak=(self.jump_fraction-curvature-.5*(self.acceleration_span*self.source_slope+
              self.braking_span*end_speed))/(1-.5*(self.acceleration_span+self.braking_span))
        if t<self.acceleration_span:
            u=t/self.acceleration_span
            return (self.source_slope*t+(peak-self.source_slope)*self.acceleration_span*u**3*(1-.5*u)+
                    curvature*u*u*(6-8*u+3*u*u))
        if t>1-self.braking_span:
            u=(1-t)/self.braking_span
            return self.jump_fraction-end_speed*(1-t)-(peak-end_speed)*self.braking_span*u**3*(1-.5*u)
        return peak*t-.5*self.acceleration_span*(peak-self.source_slope)+curvature

    def _stroke_position(self,t):
        if t<=0 or t>=1: return t
        work=self.controls.copy()
        for n in range(len(work)-1,0,-1):
            for i in range(n): work[i]+=(work[i+1]-work[i])*t
        return work[0]

    def _sweep_progress(self,t):
        if t<=0 or t>=1: return t
        if t<=self.peak_time:
            return t-self.peak_time/math.pi*math.sin(math.pi*t/self.peak_time)
        tail=1-self.peak_time
        return t+tail/math.pi*math.sin(math.pi*(t-self.peak_time)/tail)

    def carry_forward_into_entry(self): self.forward_bias=.85
    def active(self): return self.length!=0
    def finished(self,sample): return sample>=self.start+self.length
    @staticmethod
    def bounded_heading(from_yaw,to_yaw):
        return from_yaw+_clamp(to_yaw-from_yaw,-MAX_SAMPLED_SWEEP,MAX_SAMPLED_SWEEP)
    def yaw(self,progress): return self.yaw0+self.yaw_distance*progress
    def opening_corner_pitch(self,sample,base,radius,entry_rate):
        if radius<=0 or abs(self.yaw_distance)<5*radius or sample<self.start or sample>=self.start+self.length or entry_rate<=0:
            return base
        span=min(1.6*SAMPLES_PER_TICK,.45*self.length,8*radius/entry_rate)
        remaining=self.start+self.length-sample
        if remaining>=span: return base
        t=1-remaining/span
        return base-entry_rate*remaining*t**3
    def pitch(self,progress):
        return self.pitch0+self.pitch_distance*(progress+self.pitch_bow*progress*(1-progress))

    def progress(self,sample):
        t=_clamp((sample-self.start)/self.length,0,1)
        t=self._stroke_time(t)
        if self.rebound_stroke:
            tail=1-self.jump_fraction; at_impulse=2.1*tail
            return (self._before_impulse(2*t,at_impulse) if t<=.5 else
                    self.jump_fraction+_smooth_segment(2*t-1,tail,at_impulse,0))
        if self.sampled_stroke:
            t-=self.time_bias*t*(1-t)
            reference=self._stroke_position(t)
            return reference if self.placement_cruise==0 else reference+self.placement_cruise*(_ramped_travel(t,self.placement_ramp)-reference)
        if self.sweep_speed: return self._sweep_progress(t)
        if self.even_speed:
            t-=self.forward_bias*t*(1-t)
            return _ramped_travel(t,self.ramp_fraction)
        peak=self.peak_time; brake_end=peak+.08; final_brake=.91
        ramp_area=(1+self.entry_speed)*peak/2
        brake_area=(brake_end-peak)*.625
        coast_area=(final_brake-brake_end)*.25
        total=ramp_area+brake_area+coast_area+(1-final_brake)*.125
        if t<=peak: return (self.entry_speed*t+(1-self.entry_speed)*t*t/(2*peak))/total
        if t<=brake_end:
            dt=t-peak
            return (ramp_area+dt-.375*dt*dt/(brake_end-peak))/total
        if t<=final_brake: return (ramp_area+brake_area+.25*(t-brake_end))/total
        left=1-t
        return 1-.125*left*left/((1-final_brake)*total)
