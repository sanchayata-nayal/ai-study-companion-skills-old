"""Local graphical front end; uses the same preflight and builder as the CLI."""
import json,queue,threading,tkinter as tk
from tkinter import ttk,filedialog
from pathlib import Path
from build_projects import load_plan,build

def make_app(root):
    root.title('Study Companion Builder');root.geometry('920x620')
    frame=ttk.Frame(root,padding=16);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Build subject study project folders',font=('Segoe UI',16,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Select an evidence-reviewed plan. Validate the upload budget, then build or refresh local folders.').pack(anchor='w',pady=(5,15))
    plan=tk.StringVar();out=tk.StringVar();messages=queue.Queue()
    def field(label,var,choose):
        row=ttk.Frame(frame);row.pack(fill='x',pady=4)
        ttk.Label(row,text=label,width=20).pack(side='left')
        ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Browse',command=choose).pack(side='left',padx=(8,0))
    field('Reviewed plan JSON',plan,lambda:plan.set(filedialog.askopenfilename(filetypes=[('JSON plans','*.json')]) or plan.get()))
    field('Output override',out,lambda:out.set(filedialog.askdirectory() or out.get()))
    ttk.Label(frame,text='Leave output override blank to use the plan. No online projects or uploads are created.').pack(anchor='w',pady=8)
    row=ttk.Frame(frame);row.pack(fill='x',pady=10)
    log=tk.Text(frame,wrap='word',font=('Consolas',10));log.pack(fill='both',expand=True)
    buttons=[]
    def run(validate):
        source=plan.get().strip();target=out.get().strip()
        if not source: log.insert('end','Choose a plan JSON first.\n');return
        for button in buttons:button.configure(state='disabled')
        log.insert('end',('Validating' if validate else 'Building')+'...\n')
        def worker():
            try:
                result=build(load_plan(Path(source)),Path(target) if target else None,validate)
                text=f"{'Validated' if validate else 'Built'} {result['project_count']} projects\n"
                if result.get('readiness'):
                    text+='SETUP ONLY: attach and inspect the selected lecture slides before teaching.\n'
                for p in result['projects']:
                    text+=f"{p['id']} {p['name']}: {p['file_count']} ready + {p['reserved_reading_slots']} reading slots + {p.get('reserved_slide_slots', 0)} slide slots = {p['projected_file_count']}/25; instructions {p['instruction_characters']} characters\n"
                text+='\n'+result['output_root']+'\n'
                messages.put(text)
            except Exception as exc:messages.put('ERROR: '+str(exc)+'\n')
        threading.Thread(target=worker,daemon=True).start()
    for label,validate in [('Validate only',True),('Build or refresh',False)]:
        button=ttk.Button(row,text=label,command=lambda v=validate:run(v));button.pack(side='left',padx=(0,10));buttons.append(button)
    def poll():
        try:
            message=messages.get_nowait();log.insert('end',message);log.see('end')
            for button in buttons:button.configure(state='normal')
        except queue.Empty:pass
        root.after(150,poll)
    poll()
    return frame

if __name__=='__main__':
    root=tk.Tk();make_app(root);root.mainloop()
