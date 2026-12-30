"""This program is supplied to the low-privilege child only. The parent never
imports or runs the generated drawing program."""
import ctypes as ct
import sys, io, json, os, traceback, random

def check_isolation():
    if sys.platform == 'linux':
        # The parent supplies no mounts, credentials or host networking.
        if os.getuid() != 65534 or os.getgid() != 65534:
            raise RuntimeError('Invalid renderer identity')
        with open('/proc/self/status', encoding='utf8') as f:
            status = dict(s.split(':', 1) for s in f if ':' in s)
        if int(status['NoNewPrivs']) != 1 or int(status['CapEff'], 16):
            raise RuntimeError('Unsafe renderer privileges')
        if not os.statvfs('/').f_flag & os.ST_RDONLY or set(os.listdir('/sys/class/net')) - {'lo'}:
            raise RuntimeError('Expected isolated network and read-only root')
        return
    if sys.platform != 'win32':
        raise RuntimeError('Unsupported renderer')

    token=ct.c_void_p()
    api=ct.WinDLL('advapi32')
    if not api.OpenProcessToken(ct.c_void_p(-1),8,ct.byref(token)):
        raise RuntimeError('Could not read renderer token')
    try:
        n=ct.c_ulong()
        flag=ct.c_ulong()
        if not api.GetTokenInformation(token,29,ct.byref(flag),4,ct.byref(n)) or flag.value!=1:
            raise RuntimeError('Renderer must be in an AppContainer')
        data=ct.create_string_buffer(2048)
        if not api.GetTokenInformation(token,30,data,len(data),ct.byref(n)) or ct.c_ulong.from_buffer(data).value:
            raise RuntimeError('Expected no AppContainer capabilities')
    finally:
        ct.windll.kernel32.CloseHandle(token)

def frame_rgb(frame):
    if isinstance(frame,Image.Image):
        frame=np.asarray(frame.convert('RGB'))
    elif isinstance(frame,(tuple,list)) and len(frame) in (3,4) and np.ndim(frame[0])==2:
        frame=np.stack(frame,axis=-1)
    else:
        frame=np.asarray(frame)
    if frame.ndim==3 and frame.shape[0] in (3,4) and frame.shape[-1] not in (3,4):
        frame=frame.transpose(1,2,0)
    if frame.ndim==2:
        frame=np.repeat(frame[...,None],3,axis=2)
    if frame.ndim!=3 or frame.shape[-1] not in (3,4) or frame.dtype.kind not in 'fiub':
        raise ValueError('Expected a color image')
    if frame.shape[0]*16!=frame.shape[1]*9 or not frame.size:
        raise ValueError('Expected a landscape 16:9 image')
    frame=frame[...,:3]
    if frame.dtype.kind=='f':
        if not np.isfinite(frame).all():raise ValueError('Non-finite frame')
        if frame.min()>=0 and frame.max()<=1:frame=frame*255
    if frame.dtype!=np.uint8:frame=np.clip(frame,0,255).astype('uint8')
    if frame.shape[:2]!=(540,960):
        frame=cv2.resize(frame,(960,540),interpolation=cv2.INTER_AREA if frame.shape[1]>960 else cv2.INTER_LINEAR)
    return np.ascontiguousarray(frame).tobytes()

def write(data):
    block=memoryview(data)
    while block:
        n=out.write(block)
        if not n: raise BrokenPipeError()
        block=block[n:]

def run():
    global cv2,np,Image
    check_isolation()
    import math
    import cv2
    import numpy as np
    from PIL import Image,ImageDraw,ImageFilter
    cv2.setNumThreads(1)
    np.random.seed(42)
    random.seed(42)
    cv2.setRNGSeed(42)
    write(b'ISOLATED\n')
    line=source.readline()
    if not line:return
    program=json.loads(line)
    env=dict(__name__='drawing',np=np,cv2=cv2,math=math,Image=Image,ImageDraw=ImageDraw,ImageFilter=ImageFilter)
    exec(compile(program,'<drawing>','exec'),env)
    render=next((env.get(k) for k in ('draw','render_frame','draw_frame','render','make_frame','frame')
                 if callable(env.get(k))),None)
    if render is None:raise ValueError('Missing frame function')
    write(b'READY\n')
    for line in source:
        rgb=frame_rgb(render(float(line)))
        write(b'RGB\n')
        write(rgb)

if __name__=='__main__':
    source=sys.stdin.buffer
    out=sys.stdout.buffer
    sys.stdin=io.StringIO()
    sys.stdout=sys.stderr=io.StringIO()
    try:run()
    except BaseException as exc:
        msg=' '.join(traceback.format_exception_only(type(exc),exc)).strip().replace('\n',' ')[:400]
        write(('ERROR '+msg+'\n').encode('utf8','replace'))
        sys.exit(1)
