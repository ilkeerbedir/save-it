"""Zip'lerden sadece gereken dosyalari, sembolik baglarsiz toplar."""
import os, shutil, sys
from elftools.elf.elffile import ELFFile
J='/tmp/apk/dis/yda/library/src/main/jniLibs/arm64-v8a/'; JF='/tmp/apk/dis/yda/ffmpeg/src/main/jniLibs/arm64-v8a/'
PY='/tmp/apk/py/arm64-v8a/usr/lib/'; FF='/tmp/apk/ff/usr/lib/'
def need(f):
    with open(f,'rb') as h:
        d=ELFFile(h).get_section_by_name('.dynamic'); return [t.needed for t in d.iter_tags() if t.entry.d_tag=='DT_NEEDED']
def kapanis(kokler, dizinler):
    var,eksik,yigin={},set(),list(kokler)
    while yigin:
        for n in need(yigin.pop()):
            if n in var or n in eksik: continue
            for d in dizinler:
                if os.path.exists(d+n): var[n]=d+n; yigin.append(d+n); break
            else: eksik.add(n)
    return var,eksik
if __name__=='__main__':
    C='/tmp/apk/motor'; shutil.rmtree(C,ignore_errors=True); os.makedirs(C+'/lib')
    dyn=PY+'python3.12/lib-dynload/'
    ATLA=('_test','_xx','xx','_ctypes_test','_curses','readline','_tkinter','_dbm','_gdbm','audioop','ossaudio','nis','spwd')
    eklentiler=[f for f in os.listdir(dyn) if f.endswith('.so') and not f.startswith(ATLA)]
    v1,e1=kapanis([J+'libpython.so','/tmp/apk/lib/libcurltarayici.so']+[dyn+f for f in eklentiler],[PY,'/tmp/apk/lib/'])
    v2,e2=kapanis([JF+'libffmpeg.so'],[FF,PY])
    cak=[n for n in v1 if n in v2 and open(v1[n],'rb').read()!=open(v2[n],'rb').read()]
    print('sistemden beklenen:',sorted(e1|e2)); print('cakisan:',cak)
    for n,y in {**v2,**v1}.items(): shutil.copyfile(y,f'{C}/lib/{n}')
    G={'test','idlelib','tkinter','turtledemo','ensurepip','lib2to3','pydoc_data','site-packages','__pycache__','lib-dynload','unittest','distutils','curses','dbm','venv'}
    def ig(d,ad): return [a for a in ad if a in G or a in('turtle.py','turtle.pyc') or a.endswith(('.a','.exe')) or a.startswith('config-') or (a.endswith('.so') and a.startswith(ATLA))]
    shutil.copytree(PY+'python3.12',C+'/lib/python3.12',ignore=ig)
    os.makedirs(C+'/lib/python3.12/lib-dynload')
    for f in eklentiler: shutil.copyfile(dyn+f,f'{C}/lib/python3.12/lib-dynload/{f}')
    shutil.copyfile('/tmp/apk/lib/libcurltarayici.so',C+'/lib/libcurltarayici.so')
