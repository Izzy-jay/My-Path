import tkinter as tk
from tkinter import ttk
from datetime import date, timedelta
import math
from theme import CARD, INPUT, BORDER, TEXT, MUTED, ACCENT, GOOD

RANGES={"1W":7,"4W":28,"12W":84,"1Y":365}
METRICS=("Shipped artifacts","Production hours")

class ActivityChart:
    """Interactive canvas chart backed by local, daily aggregated records."""
    def __init__(self,parent,store,state):
        self.store=store
        self.state=state
        self.frame=ttk.Frame(parent,style="PlainCard.TFrame",padding=(14,10))
        self.frame.pack(fill="both",expand=True)
        top=ttk.Frame(self.frame,style="PlainCard.TFrame")
        top.pack(fill="x")
        self.metric=tk.StringVar(value=state.get("metric",METRICS[0]))
        self.frequency=tk.StringVar(value=state.get("frequency","Daily"))
        self.summary=ttk.Label(top,style="CardMuted.TLabel")
        self.summary.pack(side="left")
        freq_menu=tk.Menu(top,tearoff=False,bg=INPUT,fg=TEXT,activebackground=BORDER,
                          activeforeground=TEXT,bd=0)
        for frequency in ("Daily","Weekly"):
            freq_menu.add_radiobutton(label=frequency,variable=self.frequency,
                                      value=frequency,command=self.change)
        ttk.Menubutton(top,textvariable=self.frequency,menu=freq_menu).pack(side="right")
        range_menu=tk.Menu(top,tearoff=False,bg=INPUT,fg=TEXT,activebackground=BORDER,
                           activeforeground=TEXT,bd=0)
        self.buttons={}
        for value in RANGES:
            range_menu.add_command(label=value,command=lambda v=value:self.set_range(v))
        self.range_label=tk.StringVar(value=state.get("range","4W"))
        ttk.Menubutton(top,textvariable=self.range_label,menu=range_menu).pack(side="right",padx=6)
        menu=tk.Menu(top,tearoff=False,bg=INPUT,fg=TEXT,activebackground=BORDER,
                     activeforeground=TEXT,bd=0)
        for metric in METRICS:
            menu.add_radiobutton(label=metric,variable=self.metric,value=metric,command=self.change)
        ttk.Menubutton(top,textvariable=self.metric,menu=menu).pack(side="right")
        self.canvas=tk.Canvas(self.frame,bg=CARD,highlightthickness=0,height=240)
        self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda _:self.draw())
        self.canvas.bind("<Motion>",self.hover)
        self.canvas.bind("<Leave>",lambda _:self.canvas.delete("hover"))
        self.values=[]
        self.progress=1
        self.animation=None
        self.canvas.bind("<Destroy>",self.destroy,add="+")
        self.load()

    def destroy(self,event):
        if event.widget==self.canvas and self.animation:
            self.canvas.after_cancel(self.animation)
            self.animation=None

    def set_range(self,value):
        self.state["range"]=value
        self.range_label.set(value)
        self.change()

    def change(self):
        self.state["metric"]=self.metric.get()
        self.state["frequency"]=self.frequency.get()
        self.load()
        if self.animation:
            self.canvas.after_cancel(self.animation)
        self.progress=0
        self.animate(0)

    def animate(self,step):
        self.progress=1-(1-min(step/10,1))**3
        self.draw()
        if step<10:
            self.animation=self.canvas.after(16,lambda:self.animate(step+1))
        else:
            self.animation=None

    def load(self):
        period=self.state.get("range","4W")
        days=RANGES.get(period,28)
        start=date.today()-timedelta(days=days-1)
        metric=self.metric.get()
        values={}
        if metric==METRICS[0]:
            records=self.store.rows("SELECT date,COUNT(*) n FROM shipped WHERE date>=? GROUP BY date",
                                    (start.isoformat(),))
            values={r["date"]:r["n"] for r in records}
        else:
            records=self.store.rows("SELECT date,SUM(minutes) n FROM deep_work WHERE type='Production / Building' AND date>=? GROUP BY date",
                                    (start.isoformat(),))
            values={r["date"]:r["n"]/60 for r in records}
        self.values=[(start+timedelta(days=i),values.get((start+timedelta(days=i)).isoformat(),0))
                     for i in range(days)]
        total=sum(v for _,v in self.values)
        self.summary.configure(text=(f"{total:g} artifacts" if metric==METRICS[0] else f"{total:.1f} hours")+" · last "+period)
        if self.frequency.get()=="Weekly":
            self.values=[(self.values[i][0],sum(v for _,v in self.values[i:i+7]))
                         for i in range(0,len(self.values),7)]
        self.draw()

    def draw(self):
        if not self.values: return
        c=self.canvas
        c.delete("all")
        width=max(200,c.winfo_width())
        height=max(130,c.winfo_height())
        # A quiet dark field keeps the graph legible against the surrounding surface.
        for y in range(height):
            t=y/max(1,height-1)
            rgb=tuple(round(a+(b-a)*t) for a,b in zip((28,38,51),(18,26,36)))
            c.create_line(0,y,width,y,fill="#%02x%02x%02x"%rgb)
        left,right,top,bottom=44,width-16,14,height-30
        peak=max(1,max(v for _,v in self.values))
        ceiling=math.ceil(peak/4)*4 if peak>4 else 4
        for tick in range(5):
            y=bottom-(bottom-top)*tick/4
            c.create_line(left,y,right,y,fill="#343A44")
            c.create_text(left-7,y,text=f"{ceiling*tick/4:g}",anchor="e",fill=MUTED,font=("Segoe UI",8))
        self.bounds=(left,right,top,bottom,ceiling)
        n=len(self.values)
        points=[]
        for i,(_,v) in enumerate(self.values):
            x=left+(right-left)*i/max(1,n-1)
            y=bottom-(bottom-top)*v/ceiling*self.progress
            points.extend([x,y])
        if any(v for _,v in self.values):
            c.create_polygon(left,bottom,*points,right,bottom,fill="#1C3557",outline="")
            c.create_line(*points,fill="#3B82F6",width=2,smooth=False)
        else:
            c.create_text((left+right)/2,(top+bottom)/2,text="No activity in this range",
                          fill=MUTED,font=("Segoe UI",10))
        for i in sorted({0,n//3,2*n//3,n-1}):
            x=left+(right-left)*i/max(1,n-1)
            c.create_text(x,bottom+13,text=self.values[i][0].strftime("%b %d"),
                          anchor="w" if i==0 else "e" if i==n-1 else "center",
                          fill=MUTED,font=("Segoe UI",8))

    def hover(self,event):
        if not hasattr(self,"bounds"): return
        c=self.canvas
        c.delete("hover")
        left,right,top,bottom,ceiling=self.bounds
        if not left<=event.x<=right: return
        i=round((event.x-left)/(right-left)*(len(self.values)-1))
        day,value=self.values[i]
        x=left+(right-left)*i/max(1,len(self.values)-1)
        y=bottom-(bottom-top)*value/ceiling
        c.create_line(x,top,x,bottom,fill=MUTED,dash=(3,3),tags="hover")
        c.create_oval(x-4,y-4,x+4,y+4,fill=ACCENT,outline=TEXT,tags="hover")
        label=day.strftime("%b %d")+f"  ·  {value:g}"
        tx=min(max(x,75),right-60)
        item=c.create_text(tx,top+8,text=label,anchor="n",fill=TEXT,font=("Segoe UI",9),tags="hover")
        box=c.bbox(item)
        if box:
            bg=c.create_rectangle(box[0]-5,box[1]-3,box[2]+5,box[3]+3,fill=INPUT,outline=BORDER,tags="hover")
            c.tag_lower(bg,item)
