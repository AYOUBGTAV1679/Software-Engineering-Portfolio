"""Python port of DanielAtiasYT/speed-telly core FlatLine (GPL-3.0-only)."""
from __future__ import annotations
import math
from .turn_path import SAMPLES_PER_TICK


class Arc:
    def __init__(self,yaw,pitch,end_yaw,bend,bend_late=False):
        self.start_yaw=float(yaw); self.start_pitch=float(pitch); self.bend_late=bend_late
        dx=end_yaw-yaw; dy=max(8,86-pitch); chord=math.hypot(dx,dy)
        sag=math.copysign(max(.08,min(abs(bend),abs(dx)*.1)),bend)
        offset=chord*chord/(8*sag)-sag/2
        self.center_yaw=yaw+dx/2+dy/chord*offset
        self.center_pitch=pitch+dy/2-dx/chord*offset
        x=yaw-self.center_yaw; y=pitch-self.center_pitch
        self.radius_squared=x*x+y*y; self.root_sign=(x>0)-(x<0)

    def yaw(self,pitch):
        y=pitch-self.center_pitch
        value=self.center_yaw+self.root_sign*math.sqrt(max(0,self.radius_squared-y*y))
        if not self.bend_late: return value
        t=max(0,min(1,(pitch-self.start_pitch)/max(8,86-self.start_pitch)))
        return self.start_yaw+(value-self.start_yaw)*t*t*(3-2*t)


class Entry:
    def __init__(self,start,end,from_pitch,to_pitch,in_rate,out_rate):
        self.start=start; self.end=end; self.from_pitch=from_pitch; self.to_pitch=to_pitch
        self.in_rate=in_rate; self.out_rate=out_rate
    def pitch(self,sample):
        t=max(0,min(1,(sample-self.start)/(self.end-self.start))); left=1-t
        return (self.from_pitch+(self.to_pitch-self.from_pitch)*t*t*(3-2*t)
                +t*left*(left*self.in_rate-t*self.out_rate))


class FlatLine:
    def __init__(self,*args,**kwargs):
        # Signatures: (start,duration,arc,from_pitch,to_pitch,bias)
        # or (arc,times,pitches[,gentle_entry]) / queued_opening(arc,polls,ticks,pitches)
        if args and isinstance(args[0],Arc):
            arc,times,pitches=args[:3]
            gentle=args[3] if len(args)>3 else False
            self._init_schedule(arc,times,times,pitches,gentle,same_schedule=True)
        else:
            start,duration,arc,from_pitch,to_pitch,bias=args
            self.start=int(start); self.duration=int(duration); self.arc=arc
            self.from_pitch=float(from_pitch); self.to_pitch=float(to_pitch); self.bias=float(bias)
            self.contact_times=self.stroke_times=self.contact_pitches=None
            self.gentle_entry=False

    @classmethod
    def queued_opening(cls,arc,polls,ticks,pitches):
        obj=cls.__new__(cls); obj._init_schedule(arc,polls,ticks,pitches,False,same_schedule=False); return obj

    def _init_schedule(self,arc,polls,times,pitches,gentle,same_schedule):
        self.arc=arc; self.gentle_entry=bool(gentle)
        self.contact_times=list(polls); self.stroke_times=self.contact_times if same_schedule else list(times); self.contact_pitches=list(pitches)
        if len(self.contact_times)<2 or len(self.stroke_times)!=len(self.contact_pitches):
            raise ValueError("contact schedules need at least two aligned samples")
        self.start=int(times[0]); self.duration=int(times[-1]-self.start)
        self.from_pitch=float(pitches[0]); self.to_pitch=float(pitches[-1]); self.bias=0.0

    def yaw(self,pitch): return self.arc.yaw(pitch)
    def has_contact_schedule(self): return self.contact_times is not None
    def first_contact(self): return self.contact_times[1]
    def last_sample(self,queued):
        end=self.start+self.duration
        return end+((-end)%SAMPLES_PER_TICK) if queued and self.contact_times is not None and self.stroke_times is self.contact_times else end

    def entry(self,from_sample,pitch,rate,next_poll,queued):
        poll=self.contact_times[1] if self.contact_times is not None else next_poll
        end=poll+((-poll)%SAMPLES_PER_TICK) if queued else poll
        if end<=from_sample: return None
        at=self.pitch(self.queued_sample(end,poll) if queued and self.contact_times is not None else poll)
        after=self.queued_sample(end+4,2**63-1) if queued and self.contact_times is not None else poll+4
        span=end-from_sample; rise=at-pitch
        if rise<=0: return None
        in_rate=max(0,rate*span)
        out_rate=max(0,(self.pitch(after)-at)*span/4)
        scale=min(1,3*rise/max(1e-9,math.hypot(in_rate,out_rate)))
        return Entry(from_sample,end,pitch,at,in_rate*scale,out_rate*scale)

    def contact_due(self,index,sample):
        return self.contact_times is None or (index>=0 and index+1<len(self.contact_times) and sample>=self.contact_times[index+1])

    def queued_sample(self,wall_time,press_time):
        if self.stroke_times is not self.contact_times: return wall_time
        previous_wall=previous_pose=self.start; i=1
        while i<len(self.contact_times):
            first=self.contact_times[i]; i+=1
            boundary=first+((-first)%SAMPLES_PER_TICK); last=first
            while i<len(self.contact_times) and self.contact_times[i]<=boundary:
                last=self.contact_times[i]; i+=1
            if wall_time<boundary:
                elapsed=max(0,wall_time-previous_wall)
                return previous_pose+elapsed*(first-previous_pose)//(boundary-previous_wall)
            if wall_time==boundary: return max(first,min(last,press_time))
            previous_wall=boundary; previous_pose=last
        return previous_pose

    def pitch(self,sample):
        if self.contact_times is not None: return self._opening_pitch(sample)
        t=max(0,min(1,(sample-self.start)/self.duration))
        u=t+self.bias*t*(1-t); progress=u*u*(3-2*u)
        return self.from_pitch+(self.to_pitch-self.from_pitch)*progress

    def _opening_pitch(self,sample):
        if sample<=self.start: return self.from_pitch
        if sample>=self.start+self.duration: return self.to_pitch
        i=0
        while sample>self.stroke_times[i+1]: i+=1
        span=self.stroke_times[i+1]-self.stroke_times[i]
        t=(sample-self.stroke_times[i])/span
        if self.gentle_entry and i==0:
            rest=1-t; t-=t*rest**3
        left=1-t
        return (left*left*(1+2*t)*self.contact_pitches[i]+t*t*(3-2*t)*self.contact_pitches[i+1]
                +span*t*left*(left*self._slope(i)-t*self._slope(i+1)))

    def _slope(self,i):
        if i==0: return 0.0
        a=(self.contact_pitches[i]-self.contact_pitches[i-1])/(self.stroke_times[i]-self.stroke_times[i-1])
        if i==len(self.stroke_times)-1: return a
        b=(self.contact_pitches[i+1]-self.contact_pitches[i])/(self.stroke_times[i+1]-self.stroke_times[i])
        return 0.0 if a*b<=0 else 2*a*b/(a+b)

    def yaw_speed(self,sample): return self.yaw(self.pitch(sample))-self.yaw(self.pitch(sample-1))
