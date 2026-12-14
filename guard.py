"""Local macOS write watchdog. Only metadata and counters are read."""
import ctypes as C
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
MARK = ROOT / 'holding.json'
SERVER = '/Applications/Antigravity.app/Contents/Resources/bin/language_server'
M = 1024 ** 2
INTERVAL = 5
HOLD = 25
AUTO = False
ALERT = 128
RATE = 64
lib = C.CDLL('/usr/lib/libproc.dylib')
log = logging.getLogger('ssd')
last_notice = {}

def path(pid):
    buf = C.create_string_buffer(4096)
    if lib.proc_pidpath(pid, buf, len(buf)) > 0:
        return os.fsdecode(buf.value)
    return ''

def counters(pid):
    # Darwin rusage_info_v5, including 16-byte UUID. Identity includes start time.
    a = (C.c_uint64 * 128)()
    if lib.proc_pid_rusage(pid, 5, C.byref(a)) == 0:
        return a[10], a[19], a[29]

def processes():
    buf = (C.c_int * 16384)()
    n = lib.proc_listallpids(buf, C.sizeof(buf))
    if n <= 0:
        raise RuntimeError('proc_listallpids failed')
    result = {}
    for pid in buf[:n]:
        if pid <= 1:
            continue
        v = counters(pid)
        if v:
            result[pid, v[0]] = v[1:]
    return result

def files():
    result = {}
    for p in (Path.home()/'.gemini').glob('antigravity*/brain/*/.system_generated/tasks/task-*.log'):
        try:
            st = p.lstat()
            if st.st_size >= 64*M and not p.is_symlink():
                result[p] = st.st_size, st.st_mtime_ns
        except OSError:
            continue
    return result

def suspicious(before, after, written, dt):
    if not 4 <= dt <= 9 or written < RATE*M*dt:
        return set()
    return {p for p,(size,stamp) in after.items() if p in before
            and size >= 64*M and stamp > before[p][1]
            and abs(size-before[p][0]) <= size*0.05 and written >= size*0.8}

def notice(key, msg):
    now = time.monotonic()
    if now-last_notice.get(key, -1e9) < 600:
        return
    last_notice[key] = now
    log.warning('%s', msg)
    code = 'on run argv\n display notification (item 1 of argv) with title "SSD 写入保护" sound name "Glass"\nend run'
    try:
        subprocess.run(['/usr/bin/osascript','-e',code,msg],timeout=4,check=True)
    except Exception:
        log.exception('notification failed')

def same(pid, birth):
    v = counters(pid)
    return bool(v and v[0] == birth and path(pid) == SERVER)

def recover():
    if MARK.exists():
        pid, birth = json.loads(MARK.read_text())
        if same(pid, birth):
            try:
                os.kill(pid, signal.SIGCONT)
            except ProcessLookupError:
                pass
        MARK.unlink(missing_ok=True)

def hold(pid, birth, seconds=HOLD):
    if not same(pid,birth):
        return False
    state = subprocess.run(['/bin/ps','-o','state=','-p',str(pid)],
                           capture_output=True,text=True,timeout=3).stdout.strip()
    if not state or state.startswith(('T','Z')):
        return False
    tmp = MARK.with_suffix('.tmp')
    tmp.write_text(json.dumps([pid,birth]))
    tmp.replace(MARK)
    try:
        if not same(pid,birth):
            return False
        os.kill(pid, signal.SIGSTOP)
        log.warning('暂停 %s 秒 pid=%s', seconds,pid)
        time.sleep(seconds)
    finally:
        recover()
    log.info('已解除暂停 pid=%s',pid)
    return True

def check(prev, cur, old, new, dt, streak):
    next_streak = {}
    for ident, values in cur.items():
        if ident not in prev or not 4 <= dt <= 9:
            continue
        disk, logical = (x-y for x,y in zip(values,prev[ident]))
        count = max(disk, logical)
        if count < min(RATE, ALERT)*M*dt:
            continue
        pid,birth = ident
        exe = path(pid)
        if not exe:
            continue
        if exe == SERVER:
            for p in suspicious(old,new,count,dt):
                key = (ident,p)
                next_streak[key] = streak.get(key,0)+1
                if next_streak[key] >= 3 and AUTO:
                    notice('throttle',f'Antigravity 疑似反复覆盖 {p.name}，将暂停语言服务 25 秒后恢复。请检查后台命令。')
                    if hold(pid,birth):
                        return {key:2}, True
        if disk >= ALERT*M*dt or (exe == SERVER and count >= RATE*M*dt):
            key = (ident,None)
            next_streak[key] = streak.get(key,0)+1
            if next_streak[key] == 3:
                notice(exe,f'{Path(exe).name} 持续高写入，磁盘计数 {disk/M/dt:.0f} MiB/s，逻辑写入 {logical/M/dt:.0f} MiB/s。请检查任务。')
    return next_streak, False

def snapshot():
    return time.monotonic(),processes(),files()

class Daily:
    """Approximate writes for processes visible across two samples."""
    def __init__(self):
        self.file = ROOT / 'today.json'
        self.day = time.strftime('%Y-%m-%d')
        self.data = {}
        self.saved = 0
        if self.file.exists():
            try:
                obj = json.loads(self.file.read_text())
                if obj['day'] == self.day:
                    self.data = obj['bytes']
            except (OSError, ValueError, KeyError):
                log.warning('Cannot read daily counters')

    def update(self, prev, cur):
        day = time.strftime('%Y-%m-%d')
        if day != self.day:
            self.day, self.data, self.saved = day, {}, 0
        for ident, value in cur.items():
            delta = value[0] - prev.get(ident,value)[0]
            if delta > 0:
                name = Path(path(ident[0])).name or 'unknown'
                self.data[name] = self.data.get(name,0) + delta
        if time.monotonic() - self.saved >= 60 or not self.saved:
            self.saved = time.monotonic()
            try:
                tmp = self.file.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(day=day,bytes=self.data)))
                tmp.replace(self.file)
            except OSError:
                log.warning('Cannot update daily counters')

def run():
    recover()
    daily = Daily()
    log.info('auto_pause=%s alert=%s MiB/s antigravity=%s MiB/s', AUTO, ALERT, RATE)
    start,prev,old = snapshot()
    log.info('监控启动，可读进程 %s，大日志 %s，语言服务 %s',len(prev),len(old),
             [pid for pid,b in prev if path(pid)==SERVER])
    streak = {}
    while True:
        time.sleep(INTERVAL)
        now,cur,new = snapshot()
        daily.update(prev,cur)
        streak,held = check(prev,cur,old,new,now-start,streak)
        start,prev,old = snapshot() if held else (now,cur,new)

if __name__ == '__main__':
    os.umask(0o077)
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['run','status'])
    parser.add_argument('--auto-pause',action='store_true')
    parser.add_argument('--alert',type=int,default=ALERT)
    parser.add_argument('--rate',type=int,default=RATE)
    args = parser.parse_args()
    AUTO, ALERT, RATE = args.auto_pause, args.alert, args.rate
    if min(ALERT,RATE) < 1:
        parser.error('thresholds must be positive')
    if sys.argv[1:] == ['status']:
        for name,n in sorted(Daily().data.items(),key=lambda pair:-pair[1])[:10]:
            print(f'{name}: {n/M:.1f} MiB')
        _, procs, logs = snapshot()
        print('可读取进程',len(procs),'大日志',len(logs),'暂停标记',MARK.exists())
        for (pid,b),v in procs.items():
            if path(pid)==SERVER:
                print('Antigravity',pid,'磁盘与逻辑写入字节',v)
        sys.exit()
    if args.action != 'run':
        parser.error('use status without options')
    import fcntl
    lock = (ROOT/'guard.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
    handler = RotatingFileHandler(ROOT/'events.log', maxBytes=256*1024, backupCount=2)
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    def stop(*args):
        raise SystemExit
    signal.signal(signal.SIGTERM,stop)
    try:
        run()
    except Exception:
        log.exception('监控异常，等待 launchd 重启')
        raise
    finally:
        recover()
