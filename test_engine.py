import time, json
import engine as E, effects

class Fake:
    available = True; last_error = None; path = 'fake.dll'; export = 'SetDCHU_Data'; order = 'GRB'
    def __init__(self): self.log = []
    def power(self, on): self.log.append(('on' if on else 'off',)); return 0
    def set_color(self, r, g, b): self.log.append(('color', r, g, b)); return 0
    def set_brightness(self, v): self.log.append(('bri', v)); return 0
    def set_mode(self, m): self.log.append(('mode', hex(m))); return 0

f = Fake()
e = E.LightingEngine(f); e.start()
time.sleep(0.2)
assert f.log == [('off',)], f.log

f.log.clear()
e.apply({"effect":"static","color":"#ff0000","brightness":100,"speed":1,"intensity":100,"on":True})
time.sleep(0.35)
print("static:", f.log)
assert f.log == [('on',), ('color', 255, 0, 0)], f.log
n = len(f.log); time.sleep(0.5); assert len(f.log) == n, "static should not resend"

f.log.clear()
e.apply({"effect":"breathing","color":"#00e5ff","brightness":100,"speed":1,"intensity":100,"on":True})
time.sleep(1.2)
cols = [x for x in f.log if x[0]=='color']
print("breathing frames:", len(cols), cols[:4], '...', cols[-2:])
assert 8 <= len(cols) <= 40, len(cols)
assert all(c[1] == 0 and c[3] > 0 for c in cols)

f.log.clear()
e.apply({"effect":"firmware-breath","color":"#ffffff","brightness":50,"speed":1,"intensity":100,"on":True})
time.sleep(0.3)
print("firmware:", f.log)
assert ('mode', '0x30') in f.log and ('bri', 128) in f.log

f.log.clear()
e.turn_off(); time.sleep(0.3)
print("off:", f.log)
assert f.log == [('off',)], f.log

print("--- effect samples ---")
for eff in effects.EFFECTS:
    row = [effects.frame_at({"effect":eff,"color":"#ff2a6d","brightness":100,"speed":1,"intensity":100,"on":True}, t)["rgb"] for t in (0.0,0.3,0.9,1.7)]
    print(f"{eff:10s}", row)
e.stop()
print("ENGINE OK")

