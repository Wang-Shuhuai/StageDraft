"""Local Windows renderer. Start with no AppContainer capabilities, a clean
environment and only two inherited pipe handles. No host Python fallback."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import os, msvcrt, hashlib, subprocess, threading
from contextlib import ExitStack

HOME = Path(os.environ['KD_WINDOWS_RUNTIME']).expanduser().resolve(strict=True)
NAME = 'StageDraft.Draw.'+hashlib.sha256(str(HOME).lower().encode()).hexdigest()[:20]
K = C.WinDLL('kernel32',use_last_error=True)
U = C.WinDLL('userenv',use_last_error=True)
A = C.WinDLL('advapi32',use_last_error=True)
D,V,S,H,P = W.DWORD,C.c_void_p,C.c_size_t,W.HANDLE,C.POINTER
def api(lib, name, out, *types):
    fn = getattr(lib,name)
    fn.restype=out
    fn.argtypes=types
    return fn

def ck(ok):
    if not ok: raise C.WinError(C.get_last_error())
    return ok

derive=api(U,'DeriveAppContainerSidFromAppContainerName',C.c_long,W.LPCWSTR,P(V))
free=api(A,'FreeSid',V,V)
sid_text=api(A,'ConvertSidToStringSidW',W.BOOL,V,P(W.LPWSTR))
free_text=api(K,'LocalFree',V,V)
def identity():
    p=V()
    hr=derive(NAME,C.byref(p))
    if hr: raise OSError('Cannot derive container SID: '+hex(hr & 0xffffffff))
    return p

def sid_string():
    p=identity()
    s=W.LPWSTR()
    try:
        ck(sid_text(p,C.byref(s)))
        return s.value
    finally:
        if s:free_text(C.cast(s,V))
        free(p)

class Startup(C.Structure):
    _fields_=[('cb',D),('reserved',V),('desktop',V),('title',V),
              ('xy',D*7),('flags',D),('show',W.WORD),('cb2',W.WORD),('reserved2',V),
              ('stdin',H),('stdout',H),('stderr',H),('list',V)]
class Process(C.Structure):
    _fields_=[('p',H),('t',H),('pid',D),('tid',D)]
class Caps(C.Structure):
    _fields_=[('sid',V),('caps',V),('count',D),('reserved',D)]
class Basic(C.Structure):
    _fields_=[('cpu',C.c_int64),('total',C.c_int64),('flags',D),('lo',S),('hi',S),
              ('active',D),('affinity',S),('priority',D),('sched',D)]
class Limits(C.Structure):
    _fields_=[('base',Basic),('counters',C.c_uint64*6),('memory',S),('total',S),('peak',S),('top',S)]

init=api(K,'InitializeProcThreadAttributeList',W.BOOL,V,D,D,P(S))
drop=api(K,'DeleteProcThreadAttributeList',None,V)
add=api(K,'UpdateProcThreadAttribute',W.BOOL,V,D,S,V,S,V,V)
create=api(K,'CreateProcessW',W.BOOL,W.LPCWSTR,W.LPWSTR,V,V,W.BOOL,D,V,W.LPCWSTR,P(Startup),P(Process))
job=api(K,'CreateJobObjectW',H,V,V)
limit=api(K,'SetInformationJobObject',W.BOOL,H,D,V,D)
close=api(K,'CloseHandle',W.BOOL,H)
terminate=api(K,'TerminateJobObject',W.BOOL,H,D)
wait=api(K,'WaitForSingleObject',D,H,D)
exitcode=api(K,'GetExitCodeProcess',W.BOOL,H,P(D))
spawn_lock=threading.Lock()

class Box:
    def __init__(self, script, timeout=180):
        self.done=False
        self.expired=False
        self.lock=threading.Lock()
        self.stack=ExitStack()
        try:
            with spawn_lock, ExitStack() as tmp:
                # Attach at process creation, so there is no unrestricted execution window.
                self.job=ck(job(None,None))
                self.stack.callback(close,self.job)
                limits=Limits()
                limits.base.flags=0x2000|0x100|0x8
                limits.base.active=1
                limits.memory=1024*1024*1024
                ck(limit(self.job,9,C.byref(limits),C.sizeof(limits)))
                rd,wr=os.pipe()
                self.writer=self.stack.enter_context(os.fdopen(wr,'wb',buffering=0))
                tmp.callback(os.close,rd)
                rr,ww=os.pipe()
                self.reader=self.stack.enter_context(os.fdopen(rr,'rb',buffering=1024*256))
                tmp.callback(os.close,ww)
                h0,h1=msvcrt.get_osfhandle(rd),msvcrt.get_osfhandle(ww)
                sid=identity()
                tmp.callback(free,sid)
                caps=Caps(sid,None,0,0)
                size=S()
                init(None,3,0,C.byref(size))
                attrs=C.create_string_buffer(size.value)
                ck(init(attrs,3,0,C.byref(size)))
                tmp.callback(drop,attrs)
                handles=(H*2)(h0,h1)
                jobs=(H*1)(self.job)
                for attr,value in [(0x20002,handles),(0x20009,caps),(0x2000D,jobs)]:
                    ck(add(attrs,0,attr,C.byref(value),C.sizeof(value),None,None))
                si=Startup(cb=C.sizeof(Startup),flags=0x101,stdin=h0,stdout=h1,stderr=h1,list=C.cast(attrs,V))
                pi=Process()
                exe=str(HOME/'python.exe')
                cmd=C.create_unicode_buffer(subprocess.list2cmdline([exe,'-I','-S','-B','-u','-X','utf8','-c',script]))
                root=os.environ['SystemRoot']
                env={'SystemRoot':root,'WINDIR':root,'PATH':str(HOME)+';'+root+r'\System32',
                     'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','OPENCV_OPENCL_RUNTIME':'disabled',
                     'OPENCV_LOG_LEVEL':'OFF','MKL_NUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1'}
                for key in ('USERPROFILE','APPDATA','LOCALAPPDATA','SystemDrive','TEMP','TMP','ProgramData','ProgramFiles','ProgramFiles(x86)','ProgramW6432','PUBLIC','ALLUSERSPROFILE'):
                    if os.environ.get(key):env[key]=os.environ[key]
                block=C.create_unicode_buffer('\0'.join(k+'='+v for k,v in sorted(env.items(),key=lambda kv:kv[0].upper()))+'\0')
                for h in handles:os.set_handle_inheritable(h,True)
                ck(create(exe,cmd,None,None,True,0x08080400,block,str(HOME),C.byref(si),C.byref(pi)))
                close(pi.t)
                self.proc=pi.p
                self.stack.callback(close,pi.p)
                self.stack.callback(terminate,self.job,1)
            self.timer=threading.Timer(timeout,self.timeout)
            self.timer.daemon=True
            self.timer.start()
        except BaseException:
            self.stack.close()
            raise
    def timeout(self):
        with self.lock:
            if not self.done:
                self.expired=True
                terminate(self.job,124)
    def send(self,b):
        while b:
            n=self.writer.write(b)
            if not n:raise OSError('Renderer pipe closed')
            b=b[n:]
    def status(self,ms=300):
        if wait(self.proc,ms):return 'running'
        n=D()
        ck(exitcode(self.proc,C.byref(n)))
        return hex(n.value)
    def close(self):
        with self.lock:
            if self.done:return
            self.done=True
            self.timer.cancel()
            self.stack.close()
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()
