"""Create empty portrait placeholders (<id>.dds) for every created player in the given roster slots (default: all slots found).
Usage: python make_portrait_placeholders.py [RosterCustom4 RosterCustom5 ...]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'gui'))
import model
slots = sys.argv[1:] or [s['slot'] for s in model.list_slots()]
print('portrait folder:', model.PORT_DIR)
for s in slots:
    m = model.Model(s); print(s, 'added', model.ensure_portrait_placeholders(m.d), 'placeholder files')
print('files now:', len([f for f in os.listdir(model.PORT_DIR) if f.endswith('.dds')]))
