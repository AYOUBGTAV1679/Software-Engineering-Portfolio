"""Python ports of Speed Telly's deterministic core camera algorithms.

Adapted from dev.sprintbridge.core.TurnPath, SpeedPitch and FlatLine.
Original developer: DanielAtias. Playtester: GriGlow. Security guardian: aliaggah.
Copyright (C) 2026 DanielAtias. GPL-3.0-only; see THIRD_PARTY_NOTICES.md.
Changes: Java-to-Python port, type/API adaptation, and removal of no-op
runtime integration. This module plans camera trajectories only; it does not
send input, place blocks, randomize timing, or conceal automation.
"""
from __future__ import annotations
import math
from dataclasses import dataclass


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class TurnPath:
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

    def __init__(self):
        self.controls = [0.0]*13
        self.work = [0.0]*13
        self.clear()

    def begin(self, sample, duration, from_yaw, from_pitch, to_yaw, to_pitch,
              incoming_yaw_speed=0.0, peak_time=.65, pitch_bow=0.0):
        self.rhythm = self.opening_pitch_arc = 0.0
        self.opening_return = self.sampled_stroke = self.rebound_stroke = False
        self.even_speed = self.sweep_speed = False
        self.pitch_crest_time = 0.0
        self.opening_lead = 0
        self.carried_yaw_rate = self.reversal_span = self.time_bias = 0.0
        self.placement_cruise = self.forward_bias = 0.0
        self.placement_ramp = 0.0
        self.jump_fraction = self.source_slope = self.source_acceleration = 0.0
        self.acceleration_span = self.braking_span = 0.0
        self.peak_time, self.pitch_bow = peak_time, pitch_bow
        rate = max(0.0, incoming_yaw_speed*duration/max(1.0, abs(to_yaw-from_yaw)))
        area = peak_time/2 + .05 + (.83-peak_time)*.25 + .01125
        self.entry_speed = min(.3, rate*area/max(.1, 1-rate*peak_time/2))
        self.start, self.length = int(sample), max(1, int(duration))
        self.yaw0, self.pitch0 = float(from_yaw), float(from_pitch)
        self.yaw_distance, self.pitch_distance = to_yaw-from_yaw, to_pitch-from_pitch
        self.tangent_length = self.entry_yaw_rate = self.entry_pitch_rate = 0.0
        self.pitch_crest = 0.0

    def clear(self):
        self.length = 0
        self.start = 0

    def active(self): return self.length != 0
    def finished(self, sample): return sample >= self.start+self.length
    def yaw(self, progress): return self.yaw0+self.yaw_distance*progress
    def pitch(self, progress):
        return self.pitch0+self.pitch_distance*(progress+self.pitch_bow*progress*(1-progress))

    @staticmethod
    def bounded_heading(fr, to):
        return fr+_clamp(to-fr, -TurnPath.MAX_SAMPLED_SWEEP, TurnPath.MAX_SAMPLED_SWEEP)

    def set_rhythm(self, amount): self.rhythm = _clamp(amount, -.10, .10)
    def set_opening_pitch_arc(self, degrees): self.opening_pitch_arc = degrees
    def use_even_speed(self, ramp_fraction=.22):
        self.sweep_speed=False; self.even_speed=True; self.ramp_fraction=ramp_fraction
    def use_sweep_speed(self, peak):
        self.peak_time=_clamp(peak,.1,.9); self.sweep_speed=True; self.even_speed=False

    def use_reference_stroke(self, to_blocks, mix, even_entry=True):
        family=self.TO_BLOCKS if to_blocks else self.TO_FORWARD
        mix=_clamp(mix,0,2); self.placement_cruise=(.80 if even_entry else .68) if to_blocks else 0
        self.placement_ramp=.075+.015*mix
        first=min(1,int(mix))
        for i in range(9):
            p=family[first][i]+(mix-first)*(family[first+1][i]-family[first][i])
            if to_blocks and even_entry: p=.55*p+.45*i/8
            self.controls[i+2]=p
        self.controls[0]=self.controls[1]=0.0
        self.controls[11]=self.controls[12]=1.0
        self.sampled_stroke=True

    def use_placement_stroke(self, mix, centered):
        self.use_reference_stroke(True,mix)
        if centered:
            shortfall=max(0,1-abs(self.yaw_distance)/176)
            self.placement_ramp += min(.13,shortfall*(1-self.placement_ramp))

    def continue_reference_stroke(self, rate, acceleration=0):
        if not self.sampled_stroke or self.yaw_distance==0: return
        degree=12
        tangent=_clamp(rate*self.length/self.yaw_distance,0,1)
        accel=_clamp(acceleration*self.length*self.length/self.yaw_distance,0,2)
        self.controls[1]=tangent/degree
        step=self.controls[1]+accel/(degree*(degree-1))
        self.controls[2]=self.controls[1]+step
        for i in range(3,13):
            self.controls[i]=max(self.controls[i],self.controls[i-1]+(step if i<=degree//2 else 0))

    def carry_yaw_rate(self, rate): self.carried_yaw_rate=rate
    def round_reversal(self, rate, remaining_yaw):
        if rate*remaining_yaw<=0 or rate*self.yaw_distance>=0: return
        self.carried_yaw_rate=rate
        self.reversal_span=min(self.SAMPLES_PER_TICK,2*remaining_yaw/rate)
    def set_time_bias(self,bias): self.time_bias=bias
    def carry_forward_into_entry(self): self.forward_bias=.85

    def use_rebound_stroke(self, at_jump, incoming_rate=0, incoming_acceleration=0,
                           stroke_mix=1, flowing=False):
        self.jump_fraction=at_jump
        self.source_slope=min((1 if flowing else .5)*at_jump,max(0,incoming_rate*.5))
        self.source_acceleration=min(at_jump,max(0,incoming_acceleration*.25))
        self.acceleration_span=.30+.065*stroke_mix
        self.braking_span=.22-.030*stroke_mix
        if flowing:
            self.acceleration_span*=.55; self.braking_span*=1.35
        self.rebound_stroke=True

    def pass_through_pitch(self,fraction,sight):
        self.pitch_crest_time=fraction; self.pitch_crest=sight

    def use_opening_return(self,sample,duration,from_yaw,from_pitch,to_yaw,to_pitch,
                           line,last_stroke_sample=None,peak=0):
        self.begin(sample,duration,from_yaw,from_pitch,to_yaw,to_pitch)
        if peak>0: self.use_sweep_speed(peak)
        self.opening_return=True
        last_stroke_sample=sample if last_stroke_sample is None else last_stroke_sample
        self.entry_yaw_rate=line.yaw_speed(last_stroke_sample)
        self.entry_pitch_rate=line.pitch(last_stroke_sample)-line.pitch(last_stroke_sample-1)
        self.tangent_length=self.length*.65
        if self.entry_pitch_rate>0:
            self.tangent_length=min(self.tangent_length,(90-from_pitch)/self.entry_pitch_rate)
        if self.length>2:
            progress=self._opening_progress(self.start+1)
            tail=self._tangent_weight(self.start+1)-1
            if abs(self.yaw_distance*progress+self.entry_yaw_rate*tail)>.001 or abs(self.pitch_distance*progress+self.entry_pitch_rate*tail)>.001:
                self.opening_lead=1; self.tangent_length=max(0,self.tangent_length-1)

    def _stroke_time(self,t):
        if self.rhythm==0 or t<=0 or t>=1:return t
        u=(2*t if t<.5 else 2*t-1) if self.rebound_stroke else t
        arc=4*u*(1-u)
        return t+self.rhythm*arc**3*(.5 if self.rebound_stroke else 1)

    def _opening_progress(self,sample):
        t=_clamp((sample-self.start-self.opening_lead)/max(1,self.length-self.opening_lead),0,1)
        t=self._stroke_time(t)
        return self._sweep_progress(t) if self.sweep_speed else t**3*(10+t*(6*t-15))

    def _tangent_weight(self,sample):
        if sample<=self.start:return 0
        elapsed=sample-self.start-self.opening_lead
        lead=0 if self.opening_lead==0 else 1-self._opening_progress(sample)
        if elapsed<=0 or elapsed>=self.tangent_length:return lead
        t=elapsed/self.tangent_length; left=1-t
        return lead+elapsed*left**3*(1+3*t)

    @staticmethod
    def _smooth_segment(t,distance,v0,v1):
        u=1-t
        return distance*t**3*(10+t*(6*t-15))+v0*t*u**3*(1+3*t)-v1*u*t**3*(1+3*u)

    def _before_impulse(self,t,end_speed):
        curvature=self.source_acceleration*self.acceleration_span**2/12
        peak=(self.jump_fraction-curvature-.5*(self.acceleration_span*self.source_slope+self.braking_span*end_speed))/(1-.5*(self.acceleration_span+self.braking_span))
        if t<self.acceleration_span:
            u=t/self.acceleration_span
            return self.source_slope*t+(peak-self.source_slope)*self.acceleration_span*u**3*(1-.5*u)+curvature*u**2*(6-8*u+3*u*u)
        if t>1-self.braking_span:
            u=(1-t)/self.braking_span
            return self.jump_fraction-end_speed*(1-t)-(peak-end_speed)*self.braking_span*u**3*(1-.5*u)
        return peak*t-.5*self.acceleration_span*(peak-self.source_slope)+curvature

    def _stroke_position(self,t):
        if t<=0 or t>=1:return t
        work=self.controls[:]
        for n in range(len(work)-1,0,-1):
            for i in range(n): work[i]+=(work[i+1]-work[i])*t
        return work[0]

    def _sweep_progress(self,t):
        if t<=0 or t>=1:return t
        if t<=self.peak_time:return t-self.peak_time/math.pi*math.sin(math.pi*t/self.peak_time)
        tail=1-self.peak_time
        return t+tail/math.pi*math.sin(math.pi*(t-self.peak_time)/tail)

    @staticmethod
    def _ramped_travel(t,ramp):
        area=1-ramp; edge=min(t,1-t)
        if edge<ramp:
            distance=(edge-ramp/math.pi*math.sin(math.pi*edge/ramp))/(2*area)
            return distance if t<.5 else 1-distance
        return (t-ramp/2)/area

    def progress(self,sample):
        t=_clamp((sample-self.start)/self.length,0,1); t=self._stroke_time(t)
        if self.rebound_stroke:
            tail=1-self.jump_fraction; at=2.1*tail
            return self._before_impulse(2*t,at) if t<=.5 else self.jump_fraction+self._smooth_segment(2*t-1,tail,at,0)
        if self.sampled_stroke:
            t-=self.time_bias*t*(1-t); ref=self._stroke_position(t)
            return ref if self.placement_cruise==0 else ref+self.placement_cruise*(self._ramped_travel(t,self.placement_ramp)-ref)
        if self.sweep_speed:return self._sweep_progress(t)
        if self.even_speed:
            t-=self.forward_bias*t*(1-t)
            return self._ramped_travel(t,self.ramp_fraction)
        peak=self.peak_time; brake_end=peak+.08; final=.91
        ramp_area=(1+self.entry_speed)*peak/2; brake_area=(brake_end-peak)*.625
        coast_area=(final-brake_end)*.25
        total=ramp_area+brake_area+coast_area+(1-final)*.125
        if t<=peak:return (self.entry_speed*t+(1-self.entry_speed)*t*t/(2*peak))/total
        if t<=brake_end:
            dt=t-peak
            return (ramp_area+dt-.375*dt*dt/(brake_end-peak))/total
        if t<=final:return (ramp_area+brake_area+.25*(t-brake_end))/total
        left=1-t
        return 1-.125*left*left/((1-final)*total)

    def yaw_at(self,sample):
        if self.opening_return:
            return self.yaw(self._opening_progress(sample))+self.entry_yaw_rate*self._tangent_weight(sample)
        yaw_sample=sample
        if self.pitch_crest_time>0 and self.start<sample<self.start+self.length:
            t=(sample-self.start)/self.length; u=max(0,(3*t-1)/2); bend=u*(1-u)
            yaw_sample+=round(2.58*self.length*bend*bend)
        progress=self.progress(yaw_sample); value=self.yaw(progress)
        if self.carried_yaw_rate==0 or sample<=self.start:return value
        elapsed=sample-self.start
        if self.reversal_span>0:
            u=min(1,elapsed/self.reversal_span)
            offset=self.carried_yaw_rate*self.reversal_span*(u-u**3*(1-.5*u))
            return value+offset*(1-progress)
        t=min(1,elapsed/(self.SAMPLES_PER_TICK*.4)); left=1-t
        return value+self.carried_yaw_rate*elapsed*left**3*(1+3*t)

    def pitch_at(self,sample):
        if self.pitch_crest_time>0:
            t=_clamp((sample-self.start)/self.length,0,1)
            front=self.pitch_crest-self.pitch0; back=self.pitch0+self.pitch_distance-self.pitch_crest
            a=front/self.pitch_crest_time; b=back/(1-self.pitch_crest_time)
            tangent=2*a*b/(a+b) if a*b>0 else 0
            if t<=self.pitch_crest_time:
                return self.pitch0+self._smooth_segment(t/self.pitch_crest_time,front,0,tangent*self.pitch_crest_time)
            return self.pitch_crest+self._smooth_segment((t-self.pitch_crest_time)/(1-self.pitch_crest_time),back,tangent*(1-self.pitch_crest_time),0)
        if not self.opening_return:return self.pitch(self.progress(sample))
        t=_clamp((sample-self.start)/self.length,0,1); arch=4*t*(1-t)
        return self.pitch(self._opening_progress(sample))+self.entry_pitch_rate*self._tangent_weight(sample)+self.opening_pitch_arc*arch**2

    def opening_corner_pitch(self,sample,base,radius,entry_rate):
        if radius<=0 or abs(self.yaw_distance)<5*radius or sample<self.start or sample>=self.start+self.length or entry_rate<=0:return base
        span=min(1.6*self.SAMPLES_PER_TICK,.45*self.length,8*radius/entry_rate)
        remaining=self.start+self.length-sample
        if remaining>=span:return base
        t=1-remaining/span
        return base-entry_rate*remaining*t**3


class SpeedPitch:
    def __init__(self): self.clear()
    def clear(self):
        self.active=False; self.start=0; self.end=0; self.descent=2**63-1; self.contact=0
        self.low_sight=self.high_sight=self.placement_sight=0.0
        self.remaining_drop=self.follow_time=self.approach_bias=0.0
    def lift(self,start,end,fr,to):
        self.active=True; self.start=start; self.end=max(start+1,end)
        self.low_sight=fr; self.high_sight=to; self.remaining_drop=0
        self.approach_bias=0; self.descent=2**63-1
    def approach(self,start,by,fr,target,bias):
        self.lift(start,by,fr,target); self.approach_bias=bias
        self.descent=self.contact=self.end; self.placement_sight=target
    def look_toward_ground(self,start,near_ground,fr,ground,reserve,duration):
        tail=min(reserve,max(0,ground-fr)*.18)
        self.lift(start,near_ground,fr,ground-tail)
        if tail==0:return
        self.remaining_drop=tail
        self.follow_time=max(duration,tail*(self.end-start)/(2*(self.high_sight-self.low_sight)))
    def settle(self,at,by,pitch):
        self.descent=at; self.contact=max(at+1,by); self.placement_sight=pitch
    def finished(self,sample): return self.descent!=2**63-1 and sample>=self.contact
    @staticmethod
    def _smooth(sample,fr,to):
        t=_clamp((sample-fr)/(to-fr),0,1)
        return t*t*(3-2*t)
    def at(self,sample):
        if sample>=self.contact and self.descent==self.contact:return self.placement_sight
        fraction=self._smooth(sample,self.start,self.end)
        fraction+=self.approach_bias*fraction*(1-fraction)
        lifted=self.low_sight+(self.high_sight-self.low_sight)*fraction
        if self.remaining_drop>0:
            if sample<self.end:
                t=max(0,(sample-self.start)/(self.end-self.start))
                lifted+=self.remaining_drop/self.follow_time*(self.end-self.start)*t*t*(t-1)
            else:
                elapsed=sample-self.end
                lifted+=self.remaining_drop*elapsed/(self.follow_time+elapsed)
        if sample<=self.descent:return lifted
        return lifted+(self.placement_sight-lifted)*self._smooth(sample,self.descent,self.contact)


class FlatLine:
    class Arc:
        def __init__(self,yaw,pitch,end_yaw,bend,bend_late=False):
            self.start_yaw=yaw; self.start_pitch=pitch; self.bend_late=bend_late
            dx=end_yaw-yaw; dy=max(8,86-pitch); chord=math.hypot(dx,dy)
            sag=math.copysign(max(.08,min(abs(bend),abs(dx)*.1)),bend)
            offset=chord*chord/(8*sag)-sag/2
            self.center_yaw=yaw+dx/2+dy/chord*offset
            self.center_pitch=pitch+dy/2-dx/chord*offset
            x=yaw-self.center_yaw; y=pitch-self.center_pitch
            self.radius_squared=x*x+y*y; self.root_sign=(x>0)-(x<0)
        def yaw(self,pitch):
            y=pitch-self.center_pitch
            yaw=self.center_yaw+self.root_sign*math.sqrt(max(0,self.radius_squared-y*y))
            if not self.bend_late:return yaw
            t=_clamp((pitch-self.start_pitch)/max(8,86-self.start_pitch),0,1)
            return self.start_yaw+(yaw-self.start_yaw)*t*t*(3-2*t)

    @dataclass(frozen=True)
    class Entry:
        start:int; end:int; fr:float; to:float; incoming:float; outgoing:float
        def pitch(self,sample):
            t=_clamp((sample-self.start)/(self.end-self.start),0,1); left=1-t
            return self.fr+(self.to-self.fr)*t*t*(3-2*t)+t*left*(left*self.incoming-t*self.outgoing)

    def __init__(self,start,duration,arc,from_pitch,to_pitch,bias=0,*,contact_times=None,stroke_times=None,contact_pitches=None,gentle_entry=False):
        self.start=start; self.duration=duration; self.arc=arc
        self.from_pitch=from_pitch; self.to_pitch=to_pitch; self.bias=bias
        self.contact_times=contact_times; self.stroke_times=stroke_times
        self.contact_pitches=contact_pitches; self.gentle_entry=gentle_entry
    @classmethod
    def scheduled(cls,arc,polls,ticks,pitches,gentle_entry=False):
        poll_schedule=list(polls); stroke_schedule=poll_schedule if list(polls)==list(ticks) else list(ticks)
        return cls(ticks[0],ticks[-1]-ticks[0],arc,pitches[0],pitches[-1],contact_times=poll_schedule,stroke_times=stroke_schedule,contact_pitches=list(pitches),gentle_entry=gentle_entry)
    @classmethod
    def queued_opening(cls,arc,polls,ticks,pitches):
        return cls.scheduled(arc,polls,ticks,pitches)
    def yaw(self,pitch): return self.arc.yaw(pitch)
    def has_contact_schedule(self): return self.contact_times is not None
    def first_contact(self): return self.contact_times[1]
    def contact_due(self,index,sample):
        return self.contact_times is None or (0<=index+1<len(self.contact_times) and sample>=self.contact_times[index+1])
    def last_sample(self,queued):
        end=self.start+self.duration
        return end+(-end%TurnPath.SAMPLES_PER_TICK) if queued and self.contact_times is not None and self.stroke_times is self.contact_times else end
    def queued_sample(self,wall_time,press_time):
        if self.stroke_times is not self.contact_times:return wall_time
        previous_wall=previous_pose=self.start; i=1; step=TurnPath.SAMPLES_PER_TICK
        while i<len(self.contact_times):
            first=self.contact_times[i]; i+=1
            boundary=first+(-first%step); last=first
            while i<len(self.contact_times) and self.contact_times[i]<=boundary:
                last=self.contact_times[i]; i+=1
            if wall_time<boundary:
                elapsed=max(0,wall_time-previous_wall)
                return previous_pose+elapsed*(first-previous_pose)//(boundary-previous_wall)
            if wall_time==boundary:return max(first,min(last,press_time))
            previous_wall=boundary; previous_pose=last
        return previous_pose
    def pitch(self,sample):
        if self.contact_times is not None:return self._opening_pitch(sample)
        t=_clamp((sample-self.start)/self.duration,0,1)
        u=t+self.bias*t*(1-t); progress=u*u*(3-2*u)
        return self.from_pitch+(self.to_pitch-self.from_pitch)*progress
    def _slope(self,i):
        if i==0:return 0
        a=(self.contact_pitches[i]-self.contact_pitches[i-1])/(self.stroke_times[i]-self.stroke_times[i-1])
        if i==len(self.stroke_times)-1:return a
        b=(self.contact_pitches[i+1]-self.contact_pitches[i])/(self.stroke_times[i+1]-self.stroke_times[i])
        return 0 if a*b<=0 else 2*a*b/(a+b)
    def _opening_pitch(self,sample):
        if sample<=self.start:return self.from_pitch
        if sample>=self.start+self.duration:return self.to_pitch
        i=0
        while sample>self.stroke_times[i+1]:i+=1
        span=self.stroke_times[i+1]-self.stroke_times[i]
        t=(sample-self.stroke_times[i])/span
        if self.gentle_entry and i==0:
            rest=1-t; t-=t*rest**3
        left=1-t
        return left**2*(1+2*t)*self.contact_pitches[i]+t*t*(3-2*t)*self.contact_pitches[i+1]+span*t*left*(left*self._slope(i)-t*self._slope(i+1))
    def yaw_speed(self,sample):return self.yaw(self.pitch(sample))-self.yaw(self.pitch(sample-1))
    def entry(self,fr,pitch,rate,next_poll,queued):
        poll=next_poll if self.contact_times is None else self.contact_times[1]
        end=poll+(-poll%TurnPath.SAMPLES_PER_TICK) if queued else poll
        if end<=fr:return None
        at=self.pitch(self.queued_sample(end,poll) if queued and self.contact_times is not None else poll)
        after=self.pitch(self.queued_sample(end+4,2**63-1) if queued and self.contact_times is not None else poll+4)
        span=end-fr; rise=at-pitch
        if rise<=0:return None
        incoming=max(0,rate*span); outgoing=max(0,(after-at)*span/4)
        scale=min(1,3*rise/max(1e-9,math.hypot(incoming,outgoing)))
        return self.Entry(fr,end,pitch,at,incoming*scale,outgoing*scale)
