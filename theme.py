import tkinter as tk
from tkinter import ttk

BG="#111315"
SIDE="#0B0C0E"
CARD="#1C1F24"
INPUT="#252A32"
BORDER="#343A44"
TEXT="#F1F5F9"
MUTED="#94A3B8"
ACCENT="#3B82F6"
WARN="#B45309"
DANGER="#EF4444"
GOOD="#3B82F6"

def rounded_surface(root, fill, outline, size=28, radius=9):
    """Small scalable image used by ttk's nine-slice elements."""
    image=tk.PhotoImage(master=root,width=size,height=size)
    for y in range(size):
        for x in range(size):
            dx=max(radius-x-0.5,0,x+0.5-(size-radius))
            dy=max(radius-y-0.5,0,y+0.5-(size-radius))
            distance=(dx*dx+dy*dy)**0.5
            if distance<=radius:
                edge=min(x,y,size-1-x,size-1-y)==0 or distance>radius-1
                image.put(outline if edge else fill,(x,y))
    return image

def install_surfaces(root, style):
    # Keep image references alive for the lifetime of the window.
    root.surface_images=[]
    def make(fill, border):
        image=rounded_surface(root,fill,border)
        root.surface_images.append(image)
        return image
    surface=make(CARD,BORDER)
    style.element_create("Growth.card","image",surface,border=10,sticky="nsew")
    style.layout("Card.TFrame",[("Growth.card",{"sticky":"nsew"})])
    for name,normal,hover,pressed,border in [
        ("Growth.secondary",CARD,"#2F3640",INPUT,BORDER),
        ("Growth.primary","#2563EB","#60A5FA","#2563EB",ACCENT),
        ("Growth.danger","#351C20","#492328","#29171A","#78333A")
    ]:
        element=name+".surface"
        style.element_create(element,"image",make(normal,border),
            ("pressed",make(pressed,border)),("active",make(hover,border)),border=10,sticky="nsew")
        target={"Growth.secondary":"TButton","Growth.primary":"Primary.TButton","Growth.danger":"Danger.TButton"}[name]
        style.layout(target,[(element,{"sticky":"nsew","children":[
            ("Button.padding",{"sticky":"nsew","children":[("Button.label",{"sticky":"nsew"})]})
        ]})])

def apply_theme(root):
    root.configure(bg=BG)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",11),
                    bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,
                    fieldbackground=INPUT)
    style.configure("TFrame",background=BG)
    style.configure("PlainCard.TFrame",background=CARD,borderwidth=0)
    style.configure("Card.TFrame",background=CARD,borderwidth=1,relief="solid",bordercolor=BORDER)
    style.configure("Card.TLabel",background=CARD,foreground=TEXT)
    style.configure("Muted.TLabel",foreground=MUTED,font=("Segoe UI",10))
    style.configure("CardMuted.TLabel",background=CARD,foreground=MUTED,font=("Segoe UI",10))
    style.configure("Title.TLabel",foreground=TEXT,font=("Segoe UI",22,"bold"))
    style.configure("Section.TLabel",foreground=TEXT,font=("Segoe UI",13,"bold"))
    style.configure("CardTitle.TLabel",background=CARD,foreground=TEXT,font=("Segoe UI",12,"bold"))
    style.configure("Metric.TLabel",background=CARD,foreground=TEXT,font=("Segoe UI",22,"bold"))
    style.configure("TButton",background=CARD,foreground=TEXT,bordercolor=BORDER,
                    padding=(12,6),borderwidth=1,relief="flat",font=("Segoe UI",10,"bold"))
    style.map("TButton",background=[("active","#2F3640"),("pressed",INPUT)],
              foreground=[("disabled",MUTED)],bordercolor=[("focus",ACCENT),("active",BORDER)])
    style.configure("Primary.TButton",background=ACCENT,foreground=TEXT,bordercolor=ACCENT)
    style.map("Primary.TButton",background=[("active","#60A5FA"),("pressed","#2563EB")],
              foreground=[("active",TEXT)])
    style.configure("Danger.TButton",background="#351C20",foreground="#FCA5A5",bordercolor="#78333A")
    style.map("Danger.TButton",background=[("active","#492328")])
    style.configure("TEntry",fieldbackground=INPUT,foreground=TEXT,insertcolor=TEXT,
                    bordercolor=BORDER,padding=7)
    style.map("TEntry",bordercolor=[("focus",ACCENT)])
    style.configure("TCombobox",fieldbackground=INPUT,background=INPUT,foreground=TEXT,
                    arrowcolor=MUTED,bordercolor=BORDER,padding=6)
    style.map("TCombobox",fieldbackground=[("readonly",INPUT)],foreground=[("readonly",TEXT)],
              selectbackground=[("readonly",INPUT)],selectforeground=[("readonly",TEXT)])
    style.configure("TCheckbutton",background=BG,foreground=TEXT)
    style.map("TCheckbutton",background=[("active",BG)])
    style.configure("TLabelframe",background=BG,bordercolor=BORDER)
    style.configure("TLabelframe.Label",background=BG,foreground=ACCENT)
    style.configure("Treeview",background=INPUT,fieldbackground=INPUT,foreground=TEXT,
                    borderwidth=0,rowheight=32,font=("Segoe UI",10))
    style.map("Treeview",background=[("selected",BORDER)],foreground=[("selected",TEXT)])
    style.configure("Treeview.Heading",background=CARD,foreground=MUTED,borderwidth=0,
                    font=("Segoe UI",10,"bold"),padding=(8,8))
    style.map("Treeview.Heading",background=[("active","#2F3640")])
    style.configure("Vertical.TScrollbar",background=BORDER,troughcolor=BG,arrowcolor=MUTED,borderwidth=0)
    style.configure("Horizontal.TScrollbar",background=BORDER,troughcolor=BG,arrowcolor=MUTED,borderwidth=0)
    style.configure("TProgressbar",background=GOOD,troughcolor=INPUT,bordercolor=INPUT,thickness=10)
    install_surfaces(root, style)
    root.option_add("*TCombobox*Listbox.background",INPUT)
    root.option_add("*TCombobox*Listbox.foreground",TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground",BORDER)

def card(parent, padding=16):
    return ttk.Frame(parent,style="Card.TFrame",padding=padding)

NAV=[
    ("Dashboard","◈"),("Priorities","◎"),("Calendar","▦"),("Study Planner","▤"),
    ("Daily Checklist","✓"),("Portfolio","▣"),("Deep Work & Risks","◷"),
    ("Stopping","⊘"),("Blueprint","◇"),("90-Day Test","◫"),("Settings / Export","⚙")
]
GROUPS=[
    ("WORKSPACE",NAV[:3]),
    ("LEARNING",NAV[3:5]),
    ("OUTCOMES",NAV[5:10]),
    ("SYSTEM",NAV[10:])
]

class Shell:
    def __init__(self,root,on_select):
        self.on_select=on_select
        self.buttons={}
        self.current=None
        outer=ttk.Frame(root)
        outer.pack(fill="both",expand=True)
        sidebar=tk.Frame(outer,bg=SIDE,width=228)
        sidebar.pack(side="left",fill="y")
        sidebar.pack_propagate(False)
        brand=tk.Frame(sidebar,bg=SIDE)
        brand.pack(fill="x",padx=14,pady=(18,10))
        mark=tk.Canvas(brand,width=34,height=34,bg=SIDE,highlightthickness=0)
        mark.pack(side="left",padx=(0,9))
        mark.create_rectangle(1,1,33,33,fill=INPUT,outline=BORDER)
        for x,height in [(8,9),(15,15),(22,22)]:
            mark.create_rectangle(x,27-height,x+4,27,fill=ACCENT,outline="")
        title=tk.Frame(brand,bg=SIDE)
        title.pack(side="left",fill="x",expand=True)
        tk.Label(title,text="My Path",bg=SIDE,fg=TEXT,
            font=("Segoe UI",11,"bold"),anchor="w").pack(fill="x")
        tk.Label(title,text="Anti-Trap Tracker",bg=SIDE,fg=MUTED,
            font=("Segoe UI",9),anchor="w").pack(fill="x")
        tk.Frame(sidebar,bg=BORDER,height=1).pack(fill="x",padx=14,pady=(0,4))
        for heading,items in GROUPS:
            tk.Label(sidebar,text=heading,bg=SIDE,fg=MUTED,anchor="w",
                font=("Segoe UI",8,"bold")).pack(fill="x",padx=20,pady=(8,2))
            for name,icon in items:
                row=tk.Frame(sidebar,bg=SIDE)
                row.pack(fill="x",padx=7,pady=1)
                stripe=tk.Frame(row,bg=SIDE,width=3)
                stripe.pack(side="left",fill="y")
                btn=tk.Button(row,text=icon+"   "+name,anchor="w",bd=0,relief="flat",
                    bg=SIDE,fg=MUTED,activebackground=CARD,activeforeground=TEXT,
                    font=("Segoe UI",10,"bold"),padx=9,pady=5,cursor="hand2",
                    highlightthickness=1,highlightbackground=SIDE,highlightcolor=ACCENT,
                    command=lambda n=name:on_select(n))
                btn.pack(side="left",fill="x",expand=True)
                self.buttons[name]=(row,stripe,btn)
                btn.bind("<Enter>",lambda e,n=name:self.hover(n,True))
                btn.bind("<Leave>",lambda e,n=name:self.hover(n,False))
                btn.bind("<Up>",lambda e,n=name:self.move_focus(n,-1))
                btn.bind("<Down>",lambda e,n=name:self.move_focus(n,1))
                btn.bind("<Return>",lambda e,n=name:self.activate(n))
        content=ttk.Frame(outer)
        content.pack(side="left",fill="both",expand=True)
        self.canvas=tk.Canvas(content,bg=BG,highlightthickness=0)
        scrollbar=ttk.Scrollbar(content,orient="vertical",command=self.canvas.yview)
        scrollbar.pack(side="right",fill="y")
        self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.inner=ttk.Frame(self.canvas)
        self.window=self.canvas.create_window((0,0),window=self.inner,anchor="nw")
        self.inner.bind("<Configure>",lambda _:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",lambda e:self.canvas.itemconfigure(self.window,width=e.width))
        root.bind("<MouseWheel>",self.wheel,add="+")
    def move_focus(self,name,delta):
        names=list(self.buttons)
        self.buttons[names[(names.index(name)+delta)%len(names)]][2].focus_set()
        return "break"
    def activate(self,name):
        self.on_select(name)
        return "break"
    def wheel(self,event):
        if event.widget.winfo_class() not in ("Text","Treeview","TCombobox"):
            self.canvas.yview_scroll(-int(event.delta/120),"units")
    def hover(self,name,on):
        row,stripe,btn=self.buttons[name]
        if name!=self.current:
            btn.configure(bg=CARD if on else SIDE,fg=TEXT if on else MUTED)
    def select(self,name):
        if self.current:
            row,stripe,btn=self.buttons[self.current]
            row.configure(bg=SIDE)
            stripe.configure(bg=SIDE)
            btn.configure(bg=SIDE,fg=MUTED,highlightbackground=SIDE)
        self.current=name
        row,stripe,btn=self.buttons[name]
        row.configure(bg="#1C3557")
        stripe.configure(bg=ACCENT)
        btn.configure(bg="#1C3557",fg=TEXT,highlightbackground="#1C3557")
        self.canvas.yview_moveto(0)
