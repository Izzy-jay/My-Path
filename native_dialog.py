"""Native file dialogs for the explicit browser mode."""
import json
import sys
import tkinter as tk
from tkinter import filedialog

root=tk.Tk()
root.withdraw()
root.attributes("-topmost",True)
try:
    if sys.argv[1] in ("open","open_zip","open_json"):
        kind,pattern=("My Path backup","*.zip") if sys.argv[1]=="open_zip" else (("JSON files","*.json") if sys.argv[1]=="open_json" else ("PDF files","*.pdf"))
        result=filedialog.askopenfilename(parent=root,filetypes=[(kind,pattern)])
    else:
        name=sys.argv[2]
        result=filedialog.asksaveasfilename(parent=root,initialfile=name,
            defaultextension="."+name.rsplit(".",1)[-1])
    print(json.dumps(result),flush=True)
finally:
    root.destroy()
