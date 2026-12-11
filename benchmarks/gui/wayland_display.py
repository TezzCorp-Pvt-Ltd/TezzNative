"""Move TezzNative windows and overlays between differently scaled Sway outputs."""

from pathlib import Path
import json
import os
import select
import subprocess
import sys

mode, executable, pointer = sys.argv[1:]
runtime = Path(os.environ['XDG_RUNTIME_DIR'])
sock, = runtime.glob('sway-ipc.*.sock')
def sway(*args):
    return json.loads(subprocess.check_output(['swaymsg','-s',str(sock),*args],text=True))
same = mode == 'same-scale'
active = [item for item in sway('-t','get_outputs') if item.get('active')]
if same:
    assert len(active) == 2 and all(round(item['scale'] * 96) == 120 for item in active), active
    outputs = {item['rect']['x']: item for item in active}
    assert set(outputs) == {0, 1024}, outputs
else:
    outputs = {round(item['scale'] * 96): item for item in active}
    assert set(outputs) == {120,144}, outputs

with subprocess.Popen([executable],env=dict(os.environ,TN_TEST_WAYLAND_DISPLAY_TRANSITION=mode),
                      stdout=subprocess.PIPE,text=True) as app:
    def expect(marker):
        if not select.select([app.stdout],[],[],11)[0]:
            raise RuntimeError(f'No {marker} event')
        line = app.stdout.readline()
        print(line.rstrip(),flush=True)
        assert line.startswith(marker+' '), line
        return int(line.split()[1])

    try:
        initial = expect('DISPLAY_READY')
        other, = set(outputs) - {initial}
        if mode == 'overlay':
            start = outputs[initial]['rect']
            end = outputs[other]['rect']
            bounds = (max(rect['rect']['x']+rect['rect']['width'] for rect in outputs.values()),
                      max(rect['rect']['y']+rect['rect']['height'] for rect in outputs.values()))
            command = (start['x']+start['width']-90,start['y']+39,end['x']+90,end['y']+70,*bounds)
            subprocess.run([pointer,*map(str,command)],check=True)
        else:
            assert sway('[title="^TezzNative fractional migration$"]','move','container','to','output',outputs[other]['name'])[0]['success']
        assert expect('DISPLAY_MOVED') == other
        if mode == 'overlay':
            assert sway('output',outputs[other]['name'],'disable')[0]['success']
        else:
            assert sway('[title="^TezzNative fractional migration$"]','move','container','to','output',outputs[initial]['name'])[0]['success']
        assert expect('DISPLAY_RETURNED') == initial
        assert app.wait(timeout=4) == 0
    finally:
        if app.poll() is None:
            app.kill()
if same:
    print('PASS same-scale Wayland display-change events and reported geometry')
elif mode == 'overlay':
    print('PASS overlay 125%/150% drag and recovery after output removal')
else:
    print('PASS toplevel 125%/150% movement in both directions')
