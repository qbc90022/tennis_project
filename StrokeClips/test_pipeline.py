from review import *
r=tk.Tk()
r.withdraw()
a=Review(r)
filedialog.askopenfilename=lambda **kw:str(HOME/'sample/source.mp4')
messagebox.showwarning=lambda *args:print(args)
messagebox.showerror=lambda *args:print(args)
def wait():
    if a.busy:r.after(300,wait)
    else:r.quit()
a.run()
wait()
r.after(180000,r.quit)
r.mainloop()
print(a.status['text'])
assert a.folder.parent==HOME/'runs' and len(a.shots)==5
a.close()
