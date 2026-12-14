"""Install a per-user LaunchAgent. Never modify the user's AI application."""
import argparse
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

LABEL = 'io.github.holdmycolor.ssdguard'
ROOT = Path.home() / 'Library/Application Support' / LABEL
AGENT = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
DOMAIN = f'gui/{os.getuid()}'
SERVICE = DOMAIN + '/' + LABEL
SRC = Path(__file__).resolve().parent
PYTHON = '/usr/bin/python3'

def running():
    return subprocess.run(['launchctl', 'print', SERVICE],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

def stop():
    if running():
        subprocess.run(['launchctl','bootout',SERVICE],check=True)
    for _ in range(60):
        if not running() and not (ROOT/'holding.json').exists():
            return
        time.sleep(.5)
    sys.exit('Check events.log and holding.json before removing SSDGuard.')

def main():
    os.umask(0o077)
    if sys.platform != 'darwin' or not os.getuid():
        sys.exit('Run as your macOS login user without sudo.')
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['install','uninstall'])
    opts, flags = parser.parse_known_args()
    if AGENT.is_symlink() or ROOT.is_symlink():
        sys.exit('Refusing symlinked install paths.')
    if AGENT.exists() and plistlib.loads(AGENT.read_bytes()).get('Label') != LABEL:
        sys.exit('Unexpected LaunchAgent file.')
    if opts.action == 'uninstall':
        stop()
        for name in ('guard.py','manage.py','uninstall.sh','guard.lock'):
            (ROOT/name).unlink(missing_ok=True)
        AGENT.unlink(missing_ok=True)
        print('Uninstalled. Event logs retained in', ROOT)
        return
    valid = argparse.ArgumentParser()
    valid.add_argument('--auto-pause',action='store_true')
    valid.add_argument('--rate',type=int,default=64)
    valid.add_argument('--alert',type=int,default=128)
    cfg = valid.parse_args(flags)
    if min(cfg.rate,cfg.alert) < 1:
        valid.error('thresholds must be positive')
    subprocess.run([PYTHON,'-B',str(SRC/'guard.py'),'status'],check=True)
    if cfg.auto_pause:
        print('Auto-pause may interrupt other Antigravity requests.')
    ROOT.mkdir(parents=True,exist_ok=True)
    AGENT.parent.mkdir(parents=True,exist_ok=True)
    stop()
    for name in ('guard.py','manage.py','uninstall.sh'):
        if SRC != ROOT:
            temp = ROOT/(name+'.new')
            with temp.open('xb') as f:
                f.write((SRC/name).read_bytes())
            temp.replace(ROOT/name)
    command = [PYTHON,'-B',str(ROOT/'guard.py'),'run',*flags]
    agent = dict(Label=LABEL,ProgramArguments=command,RunAtLoad=True,
                 KeepAlive=True,ThrottleInterval=5,ProcessType='Background')
    AGENT.write_bytes(plistlib.dumps(agent))
    subprocess.run(['launchctl','enable',SERVICE],check=True)
    subprocess.run(['launchctl','bootstrap',DOMAIN,str(AGENT)],check=True)
    time.sleep(2)
    state = subprocess.check_output(['launchctl','print',SERVICE],text=True)
    if 'state = running' not in state:
        sys.exit('Startup failed. Check events.log in '+str(ROOT))
    print('SSDGuard running. Auto-pause:',cfg.auto_pause,'\nLogs:',ROOT/'events.log')

if __name__ == '__main__':
    main()
