"""Local Windows executable discovery and DNG file handoff."""
import os
from pathlib import Path
import subprocess

APPS=('Photoshop','Lightroom')
NAMES={'Photoshop':('Photoshop.exe',),'Lightroom':('Lightroom.exe','LightroomCC.exe','Lightroom Classic.exe')}

def detect(app,saved=''):
    if saved and Path(saved).is_file() and Path(saved).suffix.lower()=='.exe':
        return Path(saved)
    if os.name!='nt':return None
    import winreg
    for name in NAMES[app]:
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                key=r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths'+'\\'+name
                with winreg.OpenKey(hive,key) as k:
                    p=Path(os.path.expandvars(winreg.QueryValueEx(k,None)[0].strip('"')))
                    if p.name.lower()==name.lower() and p.is_file():return p
            except (OSError,ValueError):pass
    for root in ('ProgramW6432','ProgramFiles','ProgramFiles(x86)'):
        if not os.environ.get(root):continue
        base=Path(os.environ[root])/'Adobe'
        for folder in sorted(base.glob('*'+app+'*'),key=lambda p:('Classic' in p.name,'Beta' not in p.name,p.name),reverse=True):
            for name in NAMES[app]:
                p=folder/name
                if p.is_file():return p
    return None

def commands(executable,paths):
    # Reserve space below Windows' UTF-16 command-line limit, including quoting.
    base=[str(Path(executable).resolve())]
    def units(s):return len(subprocess.list2cmdline([s]).encode('utf-16-le'))//2+1
    used=units(base[0]);cmd=base.copy()
    for path in paths:
        s=str(Path(path).resolve())
        cost=units(s)
        if used+cost>30000:
            if len(cmd)>1:yield cmd
            cmd=base.copy();used=units(base[0])
        if used+cost>30000:raise ValueError('File path too long for Windows.')
        cmd.append(s);used+=cost
    if len(cmd)>1:yield cmd

def launch(executable,paths):
    for cmd in commands(executable,paths):
        subprocess.Popen(cmd,shell=False,cwd=str(Path(cmd[0]).parent))
