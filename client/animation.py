import time, random
from pathlib import Path
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPixmap

class Face:
    def __init__(self,sprite):
        root=Path(__file__).parent/'frames'
        self.frames={p.stem:QPixmap(str(p)) for p in root.glob('*.png')}
        self.index='03'
        self.pose=3
        self.target=3
        self.state='lie'
        self.working=False
        self.last=0
        self.until=0
        self.queue=[]
        self.roll=0
        self.sleep_step=0
        self.back_sleep=False
        now=time.monotonic()
        self.next_blink=now+3
        self.next_yawn=now+random.uniform(20,45)
        self.sleep_at=now+60
        self.lie_at=0
    def activity(self):
        now=time.monotonic()
        self.lie_at=now+random.uniform(15,30)
        self.sleep_at=now+60
    def set(self,state,duration=0):
        if state not in {'lie','sleep','back','stretch','yawn','sit','happy','sad','surprised','thinking'}:
            raise ValueError('Неизвестная анимация: '+state)
        self.queue=[]
        self.back_sleep=(state=='sleep' and self.roll>0)
        self.state=state
        self.until=time.monotonic()+duration if duration else 0
        if state in ('lie','sleep','back'):
            self.target=3
            self.lie_at=0
        elif state=='stretch':
            self.target=9
        elif state=='yawn':
            self.target=13 if self.pose>=7 else 3
        else:
            self.target=13
        if state in ('sit','stretch','happy','sad','surprised','thinking'):
            self.activity()
        if state=='back':
            self.sleep_at=time.monotonic()+random.uniform(15,30)
        if state=='sleep':
            self.sleep_at=0
        if state=='lie':
            self.sleep_at=time.monotonic()+60
        if state in ('lie','sleep','back','stretch','happy','sad','surprised','yawn'):
            self.next_yawn=time.monotonic()+random.uniform(25,55)
    def wake(self):
        self.activity()
        if not self.working:
            self.set('sit')
    def start_work(self):
        self.working=True
        self.set('thinking')
    def finish_work(self):
        self.working=False
        self.activity()
        if self.state=='thinking':
            self.set('sit')
    def tick(self):
        now=time.monotonic()
        if now-self.last<.085:
            return
        self.last=now
        if self.sleep_step and self.state!='sleep':
            self.sleep_step-=1
            self.index=f'newsleep{self.sleep_step}'
            return
        if self.roll and self.state!='back' and not (self.state=='sleep' and self.back_sleep):
            self.roll-=1
            self.index=f'newroll{self.roll}' if self.roll else '03'
            return
        if self.queue:
            self.index=self.queue.pop(0)
            return
        if self.pose!=self.target:
            self.pose+=1 if self.target>self.pose else -1
            self.index=f'{self.pose:02}'
            return
        base='sit' if self.pose==13 else 'lie'
        if self.state=='back':
            if self.roll<11:
                self.roll+=1
            self.index=f'newroll{self.roll}'
            if self.sleep_at and now>=self.sleep_at:
                self.set('sleep')
            return
        if self.state=='yawn':
            self.state=base
            self.until=0
            self.next_yawn=now+random.uniform(25,55)
            prefix='sblink' if base=='sit' else 'lblink'
            self.queue=[prefix+'1',prefix+'2',prefix+'2',prefix+'1',f'{self.pose:02}']
            return
        if not self.working and self.sleep_at and now>=self.sleep_at and self.state!='sleep':
            self.set(random.choice(['sleep','back']))
            return
        if self.until and now>=self.until:
            self.until=0
            if self.state=='stretch':
                self.set('sit')
                return
            self.state='thinking' if self.working else base
            self.target=13 if self.working or base=='sit' else 3
            return
        if not self.working and self.lie_at and now>=self.lie_at:
            self.set('lie')
            return
        if self.state=='sleep':
            if self.back_sleep:
                self.roll=min(15,self.roll+1)
                self.index=f'newroll{self.roll}'
                return
            self.sleep_step=min(15,self.sleep_step+1)
            self.index=f'newsleep{self.sleep_step}'
            return
        if not self.working and now>=self.next_yawn:
            self.set('yawn')
            return
        if now>=self.next_blink and self.pose in (3,13):
            self.next_blink=now+random.uniform(3,8)
            prefix='sblink' if base=='sit' else 'lblink'
            self.queue=[prefix+'1',prefix+'2',prefix+'1']
            return
        self.index={'happy':'15','sad':'sad','surprised':'surprised','thinking':'thinking'}.get(self.state,f'{self.pose:02}')
    def draw(self,p,w,h):
        frame=self.frames.get(self.index,self.frames['03'])
        scale=max(1,int(min(w/frame.width(),h/frame.height())))
        fw=frame.width()*scale
        fh=frame.height()*scale
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform,False)
        p.drawPixmap(QRectF(int((w-fw)/2),int(h-fh),fw,fh),frame,QRectF(frame.rect()))
