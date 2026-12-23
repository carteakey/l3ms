#!/usr/bin/env python3
"""Free RAM on this PC for a large model: what uses it, which desktop apps to close, which files in /tmp are safe to delete, headless mode.

  inference-mode.py status                 RAM, swap, /tmp, open apps, CPU state. Exit 1 if --need is not met.
  inference-mode.py clean-tmp [--path DIR] [--yes]  list (or delete) leftovers in /tmp that can be made again
  inference-mode.py close NAME... [--yes]  ask the named apps to quit (names from status)
  inference-mode.py headless [--for 2h] [--yes]   stop the desktop, optionally bring it back after a time (needs sudo)
  inference-mode.py desktop [--yes]        start the desktop again (needs sudo)

Without --yes nothing changes. Skill: .agents/skills/inference-mode/SKILL.md"""
import argparse, os, re, shutil, subprocess, sys, time
from pathlib import Path

NEED = 52340        # MiB free NemoChonk needs to start, as checked by nemochonk-chonk-serve.sh: 28 layers x 1,632 + 6,144 + 500
ENGINES = ('strata', 'llama-')   # how the names of model processes start
UID = os.getuid(); CG = Path(f'/sys/fs/cgroup/user.slice/user-{UID}.slice/user@{UID}.service')
REPO = Path(__file__).resolve().parent.parent
run = lambda *a, **k: subprocess.run(a, capture_output=True, text=True, **k)
gib = lambda b: f'{b / 2**30:5.1f} GiB'


def meminfo():
    return {m[0]: int(m[1]) * 1024 for m in re.findall(r'^(\S+):\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)}


def procs(cg):
    out = []
    for f in [cg / 'cgroup.procs', *cg.rglob('cgroup.procs')]:
        try: out += [int(p) for p in f.read_text().split()]
        except OSError: pass
    return sorted(set(out))


def comm(pid):
    try: return Path(f'/proc/{pid}/comm').read_text().strip()
    except OSError: return ''


def apps():
    """Desktop apps started from the menu, a file or autostart: one systemd unit each."""
    own, out = Path('/proc/self/cgroup').read_text(), []
    for cg in CG.rglob('app-*'):
        if not cg.name.endswith(('.service', '.scope')): continue
        try: use = sum(int((cg / f).read_text()) for f in ('memory.current', 'memory.swap.current'))
        except (OSError, ValueError): continue
        pids = procs(cg)
        if not pids: continue
        name = re.sub(r'^app-|(@.*|-\d+)?\.(service|scope)$', '', cg.name.replace('\\x2d', '-'))
        shells = sum(comm(p) in ('zsh', 'bash', 'fish') for p in pids)
        out.append(dict(name=name, unit=cg.name, use=use, pids=pids, shells=shells, own=cg.name in own))
    return sorted(out, key=lambda a: -a['use'])


def status(a):
    m = meminfo(); engine = 0
    for p in Path('/proc').glob('[0-9]*'):
        if comm(p.name).startswith(ENGINES):
            s = (p / 'status').read_text(); engine += sum(int(x) for x in re.findall(r'(?:RssAnon|RssShmem):\s+(\d+)', s)) * 1024  # mapped files already count as available
    free = m['MemAvailable']
    print(f'RAM available      {gib(free)} of {gib(m["MemTotal"])}')
    if engine: print(f'  + model loaded   {gib(engine)}   (comes back when it stops)')
    z = run('zramctl', '--bytes', '--noheadings', '--output', 'DATA,TOTAL').stdout.split()
    if len(z) >= 2: print(f'compressed swap    {gib(int(z[0]))} of data in {gib(int(z[1]))} of RAM')
    t = shutil.disk_usage('/tmp'); print(f'/tmp (in RAM)      {gib(t.used)}')
    r = run('bash', str(REPO / 'maintenance/cpu-power-state.sh'), 'check')
    print('CPU power state   ', 'ready' if r.returncode == 0 else 'not ready, see maintenance/cpu-power-state.sh check')
    print('desktop           ', run('systemctl', 'is-active', 'display-manager').stdout.strip())
    print('\nOpen apps (RAM + swap):')
    for x in apps():
        note = ' <- this session runs in it' if x['own'] else f' <- {x["shells"]} open shells' if x['shells'] else ''
        if x['use'] > 20 * 2**20 or note: print(f'  {gib(x["use"])}  {x["name"]}{note}')
    big, mine = {}, {p for x in apps() for p in x['pids']}
    for p in Path('/proc').glob('[0-9]*'):
        try: s = (p / 'status').read_text()
        except OSError: continue
        if int(p.name) not in mine and not comm(p.name).startswith(ENGINES):
            n = big.setdefault(comm(p.name), [0, 0]); n[0] += sum(int(x) for x in re.findall(r'(?:RssAnon|VmSwap):\s+(\d+)', s)) * 1024; n[1] += 1
    print('\nLargest other programs (terminals, agents, servers; close these by hand):')
    for k, (n, c) in sorted(big.items(), key=lambda i: -i[1][0])[:6]: print(f'  {gib(n)}  {k} ({c} processes)')
    ok = (free + engine) // 2**20 >= a.need
    print(f'\nNeed {a.need} MiB with the model stopped: {"enough" if ok else "NOT ENOUGH"} ({(free + engine) // 2**20} MiB)')
    return 0 if ok else 1


def in_use():
    """Every /tmp path some process has open, runs from or maps."""
    s = set()
    for p in Path('/proc').glob('[0-9]*'):
        for l in [p / 'cwd', p / 'exe', *(p / 'fd').glob('*')] if os.access(p / 'fd', os.R_OK) else []:
            try: s.add(os.readlink(l))
            except OSError: pass
        try: s.update(re.findall(r'(/tmp/\S+)', (p / 'maps').read_text()))
        except OSError: pass
    return [x for x in s if x.startswith('/tmp/')]


def newest(path):
    t = path.lstat().st_mtime
    for d, _, fs in os.walk(path):
        for f in fs:
            try: t = max(t, os.lstat(os.path.join(d, f)).st_mtime)
            except OSError: pass
    return t


def size(path): return int(run('du', '-sxB1', str(path)).stdout.split()[0])


def why_safe(p):
    """The reason this path can be made again, or None. Anything not recognised stays."""
    if p.is_symlink(): return None
    if not p.is_dir(): return 'CUDA compiler leftover' if p.parent == Path('/tmp') and p.name.startswith('tmpxft_') else None
    if (p / 'pyvenv.cfg').is_file(): return 'Python environment'
    tag = p / 'CACHEDIR.TAG'
    if tag.is_file() and tag.read_bytes().startswith(b'Signature: 8a477f597d28d172789f06886806bc55'): return 'marked as a cache'
    if (p / '.git').is_dir():
        g = lambda *a: run('git', '-C', str(p), *a)
        clean = [g('status', '--porcelain', '--ignored'), g('stash', 'list'), g('log', '--oneline', '-1', 'HEAD', '--branches', '--tags', '--not', '--remotes')]
        if g('remote').stdout.strip() and all(r.returncode == 0 and not r.stdout.strip() for r in clean): return 'clean git clone, all pushed'
    return None


def clean_tmp(a):
    used, now, found = in_use(), time.time(), []
    def walk(d, depth):
        try: es = sorted(d.iterdir())
        except OSError: return
        for e in es:
            try:
                if e.lstat().st_uid != UID: continue
                r = why_safe(e)
            except OSError: continue
            if r: found.append((e, r))
            elif e.is_dir() and not e.is_symlink() and depth < 6 and not (e / '.git').exists(): walk(e, depth + 1)
    root = Path(os.path.realpath(a.path))
    if root != Path('/tmp') and Path('/tmp') not in root.parents: sys.exit('--path must be inside /tmp')
    walk(root, 0); total = 0
    for e, r in found:
        busy = any(u == str(e) or u.startswith(f'{e}/') for u in used); age = (now - newest(e)) / 3600
        keep = 'in use' if busy else f'changed {age:.0f} h ago' if age < a.hours else ''
        n = size(e)
        if n < 2**20: continue
        if not keep:
            total += n
            if a.yes: shutil.rmtree(e) if e.is_dir() else e.unlink()
        print(f'{"keep   " if keep else "deleted" if a.yes else "safe   "} {gib(n)}  {e}  ({r}{"; " + keep if keep else ""})')
    print(f'\n{"Deleted" if a.yes else "Safe to delete"}: {gib(total)}')
    print('Largest folders left, not recognised as safe. Look inside and ask before deleting:')
    tops = [p for p in [*Path('/tmp').iterdir(), *Path(f'/tmp/claude-{UID}/s').glob('*')] if p.exists() and p.lstat().st_uid == UID and p.name != f'claude-{UID}']
    for n, p in sorted(((size(p), p) for p in tops), reverse=True)[:8]: print(f'  {gib(n)}  {p}  (changed {(now - newest(p)) / 3600:.0f} h ago)')


def close(a):
    todo, bad = [], 0
    for n in a.names:
        hit = [x for x in apps() if x['name'].lower() == n.lower()] or [x for x in apps() if n.lower() in x['name'].lower()]
        if len({x['name'] for x in hit}) != 1: print(f'{n}: {"no open app with this name" if not hit else "matches " + ", ".join(x["name"] for x in hit)}'); bad = 1; continue
        if any(x['own'] for x in hit): print(f'{n}: this session runs in it, not closing'); bad = 1; continue
        todo += hit
    for x in todo:
        cmd = Path(f'/proc/{x["pids"][0]}/cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')[:100]
        print(f'{"closing" if a.yes else "would close"} {x["name"]} ({gib(x["use"]).strip()}): {cmd}')
        if a.yes: run('systemctl', '--user', 'kill', '--signal=TERM', x['unit'])  # a normal quit; never forced
    if a.yes and todo:
        for _ in range(15):
            left = {x['unit'] for x in apps()} & {x['unit'] for x in todo}
            if not left: break
            time.sleep(1)
        for x in todo:
            if x['unit'] in left: print(f'still open: {x["name"]} (may be asking to save something)'); bad = 1
        print(f'RAM available: {gib(meminfo()["MemAvailable"])}')
    return bad


def desktop(a):
    on = a.cmd == 'desktop'
    if on: cmd = 'sudo systemctl start display-manager'
    else:
        if run('loginctl', 'show-user', str(UID), '-p', 'Linger', '--value').stdout.strip() != 'yes': sys.exit('Lingering is off, so your sessions and models would stop too. First: loginctl enable-linger')
        ssh = [s for s in ('sshd', 'tailscaled') if run('systemctl', 'is-active', s).stdout.strip() == 'active']
        print('Closes every desktop app. Still works afterwards:', ', '.join(ssh + ['background services, and the text console (Ctrl+Alt+F3)']))
        if a.time and not re.fullmatch(r'\d+(m|h|min)', a.time): sys.exit('--for takes a time such as 90m or 2h')
        cmd = (f'sudo systemd-run --on-active={a.time} --unit=desktop-back systemctl start display-manager && ' if a.time else '') + 'sudo systemctl stop display-manager'
        print('Back to the desktop: maintenance/inference-mode.py desktop --yes')
    if not a.yes or not sys.stdin.isatty(): print('Run this in your own terminal, it asks for your password:\n  ' + cmd); return 0
    return subprocess.run(cmd, shell=True).returncode


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest='cmd', required=True)
c = s.add_parser('status'); c.add_argument('--need', type=int, default=NEED, help='MiB the model needs')
c = s.add_parser('clean-tmp'); c.add_argument('--yes', action='store_true'); c.add_argument('--hours', type=float, default=12, help='keep anything changed more recently'); c.add_argument('--path', default='/tmp', help='only look inside this folder')
c = s.add_parser('close'); c.add_argument('names', nargs='+'); c.add_argument('--yes', action='store_true')
c = s.add_parser('headless'); c.add_argument('--for', dest='time'); c.add_argument('--yes', action='store_true')
c = s.add_parser('desktop'); c.add_argument('--yes', action='store_true')
a = p.parse_args(); sys.exit({'status': status, 'clean-tmp': clean_tmp, 'close': close}.get(a.cmd, desktop)(a))
